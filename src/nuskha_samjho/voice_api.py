"""Authenticated HTTP endpoints for ElevenLabs voice conversations."""

from __future__ import annotations

import json
import hmac
import threading
import time
from contextlib import asynccontextmanager
from collections import deque
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from nuskha_samjho.application.service import analyze_text
from nuskha_samjho.config import Settings, load_settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode, safe_message

LanguageCode = Literal["en", "ur", "ps"]
_WEBRTC_TOKEN_URL = "https://api.elevenlabs.io/v1/convai/conversation/token"
_MAX_REQUEST_BODY_BYTES = 32 * 1024
_MAX_TOKEN_RESPONSE_BYTES = 16 * 1024
_ANSWER_LIMIT = (10, 60.0)  # requests per client IP per window
_SESSION_LIMIT = (5, 60.0)
_RATE_LIMITS = {
    "answer": _ANSWER_LIMIT,
    "voice_session": _SESSION_LIMIT,
}
_ANALYZE_LOCK = threading.Lock()


async def _send_json_error(send, status_code: int, detail: str) -> None:
    body = json.dumps({"detail": detail}, separators=(",", ":")).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class _RequestBodyLimitMiddleware:
    """Buffer only voice API bodies, with a hard cap for declared and streamed data."""

    _VOICE_PATHS = {
        ("POST", "/webhooks/elevenlabs/answer"),
        ("GET", "/api/voice/session"),
    }

    def __init__(self, app, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope["type"] != "http"
            or (scope.get("method"), scope.get("path")) not in self._VOICE_PATHS
        ):
            await self.app(scope, receive, send)
            return

        content_lengths = [
            value
            for name, value in scope.get("headers", [])
            if name.lower() == b"content-length"
        ]
        if len(content_lengths) > 1:
            await _send_json_error(send, 400, "Invalid request.")
            return
        if content_lengths:
            try:
                declared_length = int(content_lengths[0])
            except ValueError:
                await _send_json_error(send, 400, "Invalid request.")
                return
            if declared_length < 0:
                await _send_json_error(send, 400, "Invalid request.")
                return
            if declared_length > self.max_body_bytes:
                await _send_json_error(send, 413, "Request body too large.")
                return

        messages = []
        body_size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            body_size += len(message.get("body", b""))
            if body_size > self.max_body_bytes:
                await _send_json_error(send, 413, "Request body too large.")
                return
            messages.append(message)
            if not message.get("more_body", False):
                break

        message_index = 0

        async def replay_receive():
            nonlocal message_index
            if message_index < len(messages):
                message = messages[message_index]
                message_index += 1
                return message
            return await receive()

        await self.app(scope, replay_receive, send)


def _validate_bearer_secrets(settings: Settings) -> None:
    webhook_token = settings.elevenlabs_webhook_token
    session_token = settings.voice_session_token
    if (
        not isinstance(webhook_token, str)
        or not webhook_token.strip()
        or not isinstance(session_token, str)
        or not session_token.strip()
    ):
        raise RuntimeError("Voice API bearer secrets must be configured.")
    if hmac.compare_digest(
        webhook_token.encode("utf-8"), session_token.encode("utf-8")
    ):
        raise RuntimeError("Voice API bearer secrets must be different.")


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    language: LanguageCode


class AnswerResponse(BaseModel):
    answer: str


class VoiceSessionResponse(BaseModel):
    token: str
    conversation_id: str


class _RateLimiter:
    """Small process-local sliding-window limiter keyed by endpoint and client IP."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[tuple[str, str], deque[float]] = {}

    def allow(
        self, endpoint: str, client_ip: str, limit: int, window_seconds: float
    ) -> bool:
        now = time.monotonic()
        key = (endpoint, client_ip)
        with self._lock:
            for old_key, old_events in tuple(self._events.items()):
                old_window = (
                    window_seconds
                    if old_key[0] == endpoint
                    else _RATE_LIMITS[old_key[0]][1]
                )
                while old_events and now - old_events[0] >= old_window:
                    old_events.popleft()
                if not old_events:
                    del self._events[old_key]
            events = self._events.setdefault(key, deque())
            if len(events) >= limit:
                return False
            events.append(now)
            return True


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the voice API with environment-backed settings by default."""
    configured = settings or load_settings()
    limiter = _RateLimiter()

    @asynccontextmanager
    async def lifespan(_api: FastAPI):
        _validate_bearer_secrets(configured)
        yield

    api = FastAPI(
        title="Nuskha Samjho Voice API",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    api.add_middleware(
        _RequestBodyLimitMiddleware, max_body_bytes=_MAX_REQUEST_BODY_BYTES
    )

    @api.exception_handler(RequestValidationError)
    async def invalid_request_handler(
        _request: Request, _error: RequestValidationError
    ) -> JSONResponse:
        # FastAPI's default validation body can echo submitted input values.
        return JSONResponse(status_code=422, content={"detail": "Invalid request."})

    @api.middleware("http")
    async def rate_limit_voice_routes(request: Request, call_next):
        route_policy = {
            ("POST", "/webhooks/elevenlabs/answer"): ("answer", _ANSWER_LIMIT),
            ("GET", "/api/voice/session"): ("voice_session", _SESSION_LIMIT),
        }.get((request.method, request.url.path))
        if route_policy is not None:
            endpoint, policy = route_policy
            client_ip = request.client.host if request.client else "unknown"
            if not limiter.allow(endpoint, client_ip, *policy):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Try again later."},
                    headers={"Retry-After": str(int(policy[1]))},
                )
        return await call_next(request)

    def authenticate(request: Request, configured_token: str | None) -> None:
        authorization = request.headers.get("authorization", "")
        scheme, separator, supplied_token = authorization.partition(" ")
        if (
            not configured_token
            or not isinstance(configured_token, str)
            or not separator
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(
                supplied_token.encode("utf-8"), configured_token.encode("utf-8")
            )
        ):
            raise HTTPException(
                status_code=401,
                detail="Unauthorized.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @api.post("/webhooks/elevenlabs/answer", response_model=AnswerResponse)
    def answer(request: Request, payload: AnswerRequest) -> AnswerResponse:
        authenticate(request, configured.elevenlabs_webhook_token)
        question = payload.question.strip()
        if not question or len(question) > configured.help_text_chars:
            raise HTTPException(status_code=422, detail="Invalid request.")
        try:
            # The existing Gemini runner temporarily mutates process-wide GOOGLE_API_KEY.
            with _ANALYZE_LOCK:
                result = analyze_text(question, payload.language, configured)
            return AnswerResponse(answer=result.plain_text)
        except SafeApplicationError as error:
            return AnswerResponse(answer=safe_message(error.code))
        except Exception:
            return AnswerResponse(
                answer=safe_message(UserMessageCode.PROCESSING_FAILED)
            )

    @api.get("/api/voice/session", response_model=VoiceSessionResponse)
    def voice_session(request: Request) -> VoiceSessionResponse:
        authenticate(request, configured.voice_session_token)
        api_key = configured.elevenlabs_api_key
        agent_id = configured.elevenlabs_agent_id
        if not api_key or not agent_id:
            raise HTTPException(
                status_code=503, detail="Voice session could not be started."
            )

        try:
            timeout = httpx.Timeout(connect=3.0, read=8.0, write=3.0, pool=3.0)
            with httpx.Client(timeout=timeout) as client:
                with client.stream(
                    "GET",
                    _WEBRTC_TOKEN_URL,
                    params={"agent_id": agent_id},
                    headers={"xi-api-key": api_key},
                ) as response:
                    response.raise_for_status()
                    content_length = response.headers.get("content-length")
                    if content_length is not None:
                        try:
                            declared_length = int(content_length)
                        except ValueError:
                            raise ValueError("Invalid token response") from None
                        if (
                            declared_length < 0
                            or declared_length > _MAX_TOKEN_RESPONSE_BYTES
                        ):
                            raise ValueError("Token response too large")
                    response_chunks = []
                    response_size = 0
                    for chunk in response.iter_bytes(chunk_size=4096):
                        response_size += len(chunk)
                        if response_size > _MAX_TOKEN_RESPONSE_BYTES:
                            raise ValueError("Token response too large")
                        response_chunks.append(chunk)
                payload = json.loads(b"".join(response_chunks))
            if not isinstance(payload, dict):
                raise ValueError("Invalid token response")
            token = payload.get("token")
            conversation_id = payload.get("conversation_id")
            if not (
                isinstance(token, str)
                and token
                and isinstance(conversation_id, str)
                and conversation_id
            ):
                raise ValueError("Invalid token response")
            return VoiceSessionResponse(token=token, conversation_id=conversation_id)
        except Exception:
            # Never include the provider response, API key, token, or exception text.
            raise HTTPException(
                status_code=503, detail="Voice session could not be started."
            ) from None

    return api


app = create_app()
