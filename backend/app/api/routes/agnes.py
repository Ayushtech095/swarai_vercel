"""Server-side gateway to Agnes AI.

The browser measures pitch and timing locally and sends Agnes the note-by-note results for coaching.
This route keeps the Agnes API key on the server (Agnes advises against putting keys in front-end code),
restricts what can be sent, and rate-limits per user so one account can't burn the shared quota.
The path mirrors the OpenAI-compatible API, so the web app uses the same client code either way.
"""

import json
import math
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

MAX_MESSAGES = 40
MAX_TOTAL_CHARS = 60_000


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
    return HTTPException(status.HTTP_502_BAD_GATEWAY, f"Agnes AI error {resp_status}: {detail[:200]}".rstrip(": "))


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
    upstream = client.build_request(
        "POST",
        f"{settings.agnes_base_url.rstrip('/')}/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {settings.agnes_api_key}"},
    )
    try:
        resp = await client.send(upstream, stream=True)
    except httpx.TimeoutException as exc:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Agnes AI took too long to answer") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach Agnes AI") from exc

    if resp.status_code >= 400:
        raw = await resp.aread()
        await resp.aclose()
        raise _upstream_error(resp.status_code, raw.decode(errors="replace"))

    if body.stream and resp.headers.get("content-type", "").startswith("text/event-stream"):

        async def relay():
            try:
                async for chunk in resp.aiter_bytes():  # decoded, since we re-serve without content-encoding
                    yield chunk
            finally:
                await resp.aclose()

        return StreamingResponse(relay(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    try:
        data = (await resp.aread()).decode()
    finally:
        await resp.aclose()
    try:
        return JSONResponse(json.loads(data))
    except ValueError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Agnes AI sent an unreadable reply") from exc
