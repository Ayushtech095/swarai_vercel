"""Server-side gateway to Agnes AI.

The browser measures pitch and timing locally and sends Agnes the note-by-note results for coaching.
This route keeps the Agnes API key on the server (Agnes advises against putting keys in front-end code),
restricts what can be sent, and rate-limits per user so one account can't burn the shared quota.
The path mirrors the OpenAI-compatible API, so the web app uses the same client code either way.
"""

import asyncio
import json
import logging
import math
import time
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app.api.deps import CurrentUser
from app.core.config import Settings, get_settings
from app.services.ratelimit import SlidingWindowLimiter

router = APIRouter(prefix="/agnes", tags=["agnes ai"])
limiter = SlidingWindowLimiter(window=60.0)
log = logging.getLogger("swarai")

MAX_MESSAGES = 40
MAX_TOTAL_CHARS = 60_000
RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
MIN_RETRY_WINDOW = 3.0  # don't start another attempt with less than this many seconds of budget left


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[ChatMessage] = Field(min_length=1, max_length=MAX_MESSAGES)
    temperature: float = Field(default=0.4, ge=0, le=1.5)
    max_tokens: int = Field(default=900, ge=1)
    stream: bool = False

    @model_validator(mode="after")
    def _size(self) -> "ChatRequest":
        if sum(len(m.content) for m in self.messages) > MAX_TOTAL_CHARS:
            raise ValueError("conversation is too long")
        return self


class AgnesStatus(BaseModel):
    enabled: bool
    model: str
    models: list[str]
    requests_per_minute: int


def get_agnes_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.agnes_client


AgnesClient = Annotated[httpx.AsyncClient, Depends(get_agnes_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/status", response_model=AgnesStatus)
def agnes_status(settings: SettingsDep) -> AgnesStatus:
    """Lets the web app know whether coaching is available through this server."""
    return AgnesStatus(
        enabled=bool(settings.agnes_api_key),
        model=settings.agnes_model,
        models=settings.agnes_allowed_models,
        requests_per_minute=settings.agnes_requests_per_minute,
    )


def _upstream_error(resp_status: int, detail: str) -> HTTPException:
    if resp_status in (401, 403):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, "Agnes AI rejected the server's API key")
    if resp_status == 429:
        return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Agnes AI is busy (rate limit). Try again shortly.")
    if resp_status >= 500:  # the details are in the server log; the person just needs to know to try again
        return HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Agnes AI is having trouble right now. Try again in a moment."
        )
    return HTTPException(status.HTTP_502_BAD_GATEWAY, f"Agnes AI error {resp_status}: {detail[:200]}".rstrip(": "))


def _reply_is_usable(raw: bytes) -> bool:
    """True if Agnes sent a JSON chat completion with some text in it."""
    try:
        content = json.loads(raw)["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return False
    return bool(content.strip()) if isinstance(content, str) else bool(content)


def _retry_after_seconds(resp: httpx.Response) -> float | None:
    try:
        return float(resp.headers["retry-after"])
    except (KeyError, ValueError):
        return None


def _backoff(base: float, attempt: int, retry_after: float | None, deadline: float) -> float:
    delay = base * attempt if retry_after is None else min(retry_after, 3.0)
    return max(0.0, min(delay, deadline - time.monotonic() - MIN_RETRY_WINDOW))


async def _relay(resp: httpx.Response):
    try:
        async for chunk in resp.aiter_bytes():  # decoded, since we re-serve without content-encoding
            yield chunk
    finally:
        await resp.aclose()


@router.post("/v1/chat/completions")
async def chat_completions(body: ChatRequest, user: CurrentUser, client: AgnesClient, settings: SettingsDep):
    if not settings.agnes_api_key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Agnes AI is not configured on this server")

    model = body.model or settings.agnes_model
    if model not in settings.agnes_allowed_models:
        raise HTTPException(422, f"Model not allowed. Use one of: {', '.join(settings.agnes_allowed_models)}")

    retry_after = limiter.hit(user.id, settings.agnes_requests_per_minute)
    if retry_after is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You're asking Agnes too quickly. Wait a few seconds and try again.",
            headers={"Retry-After": str(math.ceil(retry_after))},
        )

    payload = {
        "model": model,
        "messages": [m.model_dump() for m in body.messages],
        "temperature": body.temperature,
        "max_tokens": min(body.max_tokens, settings.agnes_max_tokens),
        "stream": body.stream,
    }
    url = f"{settings.agnes_base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.agnes_api_key}"}
    deadline = time.monotonic() + settings.agnes_retry_budget_seconds
    last_error: HTTPException | None = None

    # Agnes is an outside service, so now and then a call times out, gets a 429/5xx or comes back empty. Those are
    # retried a couple of times (within a time budget) before the browser is told anything went wrong.
    for attempt in range(1, max(1, settings.agnes_max_attempts) + 1):
        remaining = deadline - time.monotonic()
        if attempt > 1 and remaining < MIN_RETRY_WINDOW:
            break
        attempt_timeout = max(MIN_RETRY_WINDOW, min(remaining, settings.agnes_timeout_seconds))
        upstream = client.build_request(
            "POST",
            url,
            json=payload,
            headers=headers,
            timeout=httpx.Timeout(attempt_timeout, connect=min(10.0, attempt_timeout)),
        )
        started = time.monotonic()
        retry_after: float | None = None
        try:
            resp = await client.send(upstream, stream=True)
        except httpx.TimeoutException:
            last_error = HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Agnes AI took too long to answer")
            log.warning("Agnes attempt %d: timed out after %.1fs", attempt, time.monotonic() - started)
        except httpx.HTTPError as exc:
            last_error = HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach Agnes AI")
            log.warning("Agnes attempt %d: connection failed (%s)", attempt, type(exc).__name__)
        else:
            if resp.status_code >= 400:
                raw = await resp.aread()
                await resp.aclose()
                last_error = _upstream_error(resp.status_code, raw.decode(errors="replace"))
                log.warning(
                    "Agnes attempt %d: HTTP %d %s", attempt, resp.status_code, raw[:200].decode(errors="replace")
                )
                if resp.status_code not in RETRYABLE_STATUSES:
                    raise last_error
                retry_after = _retry_after_seconds(resp)
            elif body.stream and resp.headers.get("content-type", "").startswith("text/event-stream"):
                return StreamingResponse(
                    _relay(resp), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
                )
            else:
                try:
                    raw = await resp.aread()
                finally:
                    await resp.aclose()
                if _reply_is_usable(raw):
                    log.info("Agnes attempt %d: ok in %.1fs", attempt, time.monotonic() - started)
                    return JSONResponse(json.loads(raw))
                last_error = HTTPException(
                    status.HTTP_502_BAD_GATEWAY, "Agnes AI didn't send a usable answer. Try again in a moment."
                )
                log.warning("Agnes attempt %d: unusable reply: %s", attempt, raw[:300].decode(errors="replace"))
        if attempt < settings.agnes_max_attempts:
            await asyncio.sleep(_backoff(settings.agnes_retry_backoff_seconds, attempt, retry_after, deadline))
    raise last_error or HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach Agnes AI")
