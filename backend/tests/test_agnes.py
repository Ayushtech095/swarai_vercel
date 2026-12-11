import json

import httpx
import pytest

from app.api.routes.agnes import get_agnes_client, limiter
from app.core.config import get_settings
from app.main import app

AGNES_URL = "https://apihub.agnes-ai.com/v1/chat/completions"
MESSAGES = [{"role": "system", "content": "You are Agnes."}, {"role": "user", "content": "Score 82/100"}]


class FakeAgnes:
    """Stands in for the Agnes AI API and records what the server sent it."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "nope"}})
        body = json.loads(request.content)
        if body["stream"]:
            chunks = "".join(
                f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in ["Hold ", "Ga ", "longer."]
            )
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=chunks + "data: [DONE]\n\n"
            )
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": '{"tips": ["x"]}'}}]})


@pytest.fixture()
def fake_agnes(monkeypatch):
    fake = FakeAgnes()
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-secret-key")
    monkeypatch.setattr(settings, "agnes_requests_per_minute", 3)
    fake_client = httpx.AsyncClient(transport=httpx.MockTransport(fake))
    app.dependency_overrides[get_agnes_client] = lambda: fake_client
    limiter.reset()
    yield fake
    app.dependency_overrides.pop(get_agnes_client, None)


def post(client, headers, **body):
    return client.post("/api/agnes/v1/chat/completions", headers=headers, json={"messages": MESSAGES, **body})


def test_status_reports_whether_agnes_is_configured(client, fake_agnes, monkeypatch):
    assert client.get("/api/agnes/status").json()["enabled"] is True
    monkeypatch.setattr(get_settings(), "agnes_api_key", None)
    assert client.get("/api/agnes/status").json()["enabled"] is False


def test_requires_sign_in(client, fake_agnes):
    assert post(client, {}).status_code == 401
    assert fake_agnes.requests == []


def test_forwards_with_server_key_default_model_and_capped_tokens(client, auth, fake_agnes):
    r = post(client, auth, max_tokens=50_000)
    assert r.status_code == 200
    assert r.json()["choices"][0]["message"]["content"] == '{"tips": ["x"]}'
    sent = fake_agnes.requests[0]
    assert str(sent.url) == AGNES_URL
    assert sent.headers["authorization"] == "Bearer server-secret-key"  # never the user's SwarAI token
    body = json.loads(sent.content)
    assert body["model"] == "agnes-2.5-flash"
    assert body["max_tokens"] == get_settings().agnes_max_tokens


def test_streams_agnes_reply_through(client, auth, fake_agnes):
    with client.stream(
        "POST", "/api/agnes/v1/chat/completions", headers=auth, json={"messages": MESSAGES, "stream": True}
    ) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        text = "".join(r.iter_text())
    assert "Hold " in text and "[DONE]" in text


def test_rejects_models_and_payloads_outside_the_rules(client, auth, fake_agnes):
    assert post(client, auth, model="gpt-4o").status_code == 422
    assert post(client, auth, messages=[{"role": "tool", "content": "x"}]).status_code == 422
    huge = [{"role": "user", "content": "a" * 19_000}] * 4
    assert post(client, auth, messages=huge).status_code == 422
    assert fake_agnes.requests == []


def test_per_user_rate_limit(client, auth, fake_agnes):
    assert [post(client, auth).status_code for _ in range(3)] == [200, 200, 200]
    blocked = post(client, auth)
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    assert len(fake_agnes.requests) == 3


@pytest.mark.parametrize(("upstream", "expected"), [(401, 502), (429, 429), (500, 502)])
def test_maps_agnes_errors(client, auth, fake_agnes, upstream, expected):
    fake_agnes.status = upstream
    r = post(client, auth)
    assert r.status_code == expected
    assert "server-secret-key" not in r.text


def test_disabled_without_key(client, auth, fake_agnes, monkeypatch):
    monkeypatch.setattr(get_settings(), "agnes_api_key", None)
    assert post(client, auth).status_code == 503
