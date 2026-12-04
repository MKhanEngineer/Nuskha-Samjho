"""Tests for authenticated ElevenLabs voice API endpoints."""

from __future__ import annotations

import threading
import time
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from nuskha_samjho.config import Settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode, safe_message
from nuskha_samjho.voice_api import (
    AnswerRequest,
    _MAX_REQUEST_BODY_BYTES,
    _MAX_TOKEN_RESPONSE_BYTES,
    _RequestBodyLimitMiddleware,
    create_app,
)

WEBHOOK_TOKEN = "webhook-secret-for-test"
SESSION_TOKEN = "session-secret-for-test"
GOOGLE_KEY = "private-google-key-for-test"
ELEVENLABS_KEY = "private-elevenlabs-key-for-test"


def voice_settings(**overrides) -> Settings:
    values = {
        "google_api_key": GOOGLE_KEY,
        "help_text_chars": 20,
        "elevenlabs_api_key": ELEVENLABS_KEY,
        "elevenlabs_agent_id": "agent-test-id",
        "elevenlabs_webhook_token": WEBHOOK_TOKEN,
        "voice_session_token": SESSION_TOKEN,
    }
    values.update(overrides)
    return Settings(**values)


def answer_headers(token: str = WEBHOOK_TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def session_headers(token: str = SESSION_TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class _LocalResponse:
    def __init__(self, status_code: int, payload: dict, headers: dict | None = None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = str(payload)

    def json(self) -> dict:
        return self._payload


class _EndpointClient:
    """Call registered route functions directly without the incompatible TestClient."""

    def __init__(self, settings: Settings):
        self.app = create_app(settings)
        self.settings = settings

    def _request(self, method: str, path: str, headers: dict | None = None, body=None):
        route = next(
            route
            for route in self.app.routes
            if getattr(route, "path", None) == path
            and method in getattr(route, "methods", set())
        )
        raw_headers = [
            (key.lower().encode(), value.encode()) for key, value in (headers or {}).items()
        ]
        request = Request(
            {
                "type": "http",
                "http_version": "1.1",
                "method": method,
                "scheme": "http",
                "path": path,
                "raw_path": path.encode(),
                "query_string": b"",
                "headers": raw_headers,
                "client": ("127.0.0.1", 12345),
                "server": ("testserver", 80),
            }
        )
        try:
            if method == "POST":
                try:
                    payload = AnswerRequest.model_validate(body)
                except ValidationError as error:
                    handler = self.app.exception_handlers[RequestValidationError]
                    response = asyncio.run(handler(request, RequestValidationError(error.errors())))
                    return _LocalResponse(response.status_code, json.loads(response.body))
                result = route.endpoint(request, payload)
            else:
                result = route.endpoint(request)
            if hasattr(result, "model_dump"):
                return _LocalResponse(200, result.model_dump())
            return result
        except HTTPException as error:
            response_headers = {
                key.lower(): value for key, value in (error.headers or {}).items()
            }
            return _LocalResponse(
                error.status_code, {"detail": error.detail}, response_headers
            )

    def post(self, path: str, headers: dict | None = None, json=None):
        return self._request("POST", path, headers, json)

    def get(self, path: str, headers: dict | None = None):
        return self._request("GET", path, headers)


def _request(method: str, path: str, client_ip: str = "127.0.0.1") -> Request:
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [],
            "client": (client_ip, 12345),
            "server": ("testserver", 80),
        }
    )


@pytest.mark.parametrize("language", ["en", "ur", "ps"])
def test_answer_calls_existing_service_and_returns_plain_text(language: str) -> None:
    expected = "validated general-help answer"
    with patch(
        "nuskha_samjho.voice_api.analyze_text",
        return_value=SimpleNamespace(plain_text=expected),
    ) as analyze:
        response = _EndpointClient(voice_settings()).post(
            "/webhooks/elevenlabs/answer",
            headers=answer_headers(),
            json={"question": "  What does this say?  ", "language": language},
        )

    assert response.status_code == 200
    assert response.json() == {"answer": expected}
    analyze.assert_called_once_with("What does this say?", language, voice_settings())


@pytest.mark.parametrize(
    ("headers", "path"),
    [
        (answer_headers(SESSION_TOKEN), "/webhooks/elevenlabs/answer"),
        (session_headers(WEBHOOK_TOKEN), "/api/voice/session"),
    ],
)
def test_endpoint_bearer_secrets_are_independent(headers: dict[str, str], path: str) -> None:
    client = _EndpointClient(voice_settings())
    if path.endswith("answer"):
        response = client.post(
            path,
            headers=headers,
            json={"question": "Explain this", "language": "en"},
        )
    else:
        response = client.get(path, headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized."}


def test_answer_rejects_missing_or_wrong_bearer_token() -> None:
    client = _EndpointClient(voice_settings())
    response = client.post(
        "/webhooks/elevenlabs/answer",
        json={"question": "Explain this", "language": "en"},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized."}


@pytest.mark.parametrize("path", ["/webhooks/elevenlabs/answer", "/api/voice/session"])
def test_non_ascii_bearer_token_returns_unauthorized(path: str) -> None:
    client = _EndpointClient(voice_settings())
    headers = answer_headers("sëcret") if path.endswith("answer") else session_headers("sëcret")
    if path.endswith("answer"):
        response = client.post(
            path,
            headers=headers,
            json={"question": "Explain this", "language": "en"},
        )
    else:
        response = client.get(path, headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized."}


@pytest.mark.parametrize(
    "settings",
    [
        voice_settings(elevenlabs_webhook_token=None),
        voice_settings(elevenlabs_webhook_token="  "),
        voice_settings(voice_session_token=None),
        voice_settings(voice_session_token="  "),
        voice_settings(voice_session_token=WEBHOOK_TOKEN),
    ],
)
def test_startup_rejects_missing_blank_or_identical_bearer_secrets(
    settings: Settings,
) -> None:
    app = create_app(settings)

    async def start_app() -> None:
        async with app.router.lifespan_context(app):
            pass

    with pytest.raises(RuntimeError, match="^Voice API bearer secrets"):
        asyncio.run(start_app())


def test_startup_accepts_distinct_configured_bearer_secrets() -> None:
    app = create_app(voice_settings())

    async def start_app() -> None:
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(start_app())


def _run_body_limit_middleware(body_messages: list[dict], headers: list[tuple[bytes, bytes]]):
    downstream_called = False
    replayed_body = bytearray()
    sent = []

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        downstream_called = True
        while True:
            message = await receive()
            replayed_body.extend(message.get("body", b""))
            if not message.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    queue = iter(body_messages)

    async def receive():
        return next(queue)

    async def send(message):
        sent.append(message)

    middleware = _RequestBodyLimitMiddleware(downstream, _MAX_REQUEST_BODY_BYTES)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/webhooks/elevenlabs/answer",
        "headers": headers,
    }
    asyncio.run(middleware(scope, receive, send))
    status = next(message["status"] for message in sent if message["type"] == "http.response.start")
    return status, downstream_called, bytes(replayed_body), sent


def test_request_body_limit_rejects_oversized_stream_without_content_length() -> None:
    status, downstream_called, _body, sent = _run_body_limit_middleware(
        [
            {"type": "http.request", "body": b"x" * _MAX_REQUEST_BODY_BYTES, "more_body": True},
            {"type": "http.request", "body": b"x", "more_body": False},
        ],
        [],
    )

    assert status == 413
    assert not downstream_called
    assert b"".join(message.get("body", b"") for message in sent) == b'{"detail":"Request body too large."}'


def test_request_body_limit_checks_actual_bytes_despite_small_content_length() -> None:
    status, downstream_called, _body, _sent = _run_body_limit_middleware(
        [{"type": "http.request", "body": b"x" * (_MAX_REQUEST_BODY_BYTES + 1), "more_body": False}],
        [(b"content-length", b"1")],
    )

    assert status == 413
    assert not downstream_called


def test_request_body_limit_replays_in_limit_stream() -> None:
    expected = b"a" * _MAX_REQUEST_BODY_BYTES
    status, downstream_called, replayed_body, _sent = _run_body_limit_middleware(
        [
            {"type": "http.request", "body": expected[:10], "more_body": True},
            {"type": "http.request", "body": expected[10:], "more_body": False},
        ],
        [(b"content-length", str(len(expected)).encode())],
    )

    assert status == 200
    assert downstream_called
    assert replayed_body == expected


@pytest.mark.parametrize(
    "payload",
    [
        {"question": "hello", "language": "fr"},
        {"question": "   ", "language": "en"},
        {"question": "123456789012345678901", "language": "en"},
        {"question": "private question", "language": "en", "extra": "ignored?"},
    ],
)
def test_answer_rejects_invalid_request_without_echoing_input(payload: dict) -> None:
    response = _EndpointClient(voice_settings()).post(
        "/webhooks/elevenlabs/answer", headers=answer_headers(), json=payload
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request."}
    assert "private question" not in response.text


def test_blank_question_is_rejected_without_calling_service() -> None:
    with patch("nuskha_samjho.voice_api.analyze_text") as analyze:
        response = _EndpointClient(voice_settings()).post(
            "/webhooks/elevenlabs/answer",
            headers=answer_headers(),
            json={"question": "  ", "language": "en"},
        )

    assert response.status_code == 422
    analyze.assert_not_called()


def test_safe_application_error_returns_only_safe_answer() -> None:
    with patch(
        "nuskha_samjho.voice_api.analyze_text",
        side_effect=SafeApplicationError(UserMessageCode.CONTENT_UNAVAILABLE),
    ):
        response = _EndpointClient(voice_settings()).post(
            "/webhooks/elevenlabs/answer",
            headers=answer_headers(),
            json={"question": "Explain this", "language": "en"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "answer": safe_message(UserMessageCode.CONTENT_UNAVAILABLE)
    }
    assert GOOGLE_KEY not in response.text
    assert ELEVENLABS_KEY not in response.text


def test_unexpected_answer_error_is_hidden() -> None:
    with patch(
        "nuskha_samjho.voice_api.analyze_text",
        side_effect=RuntimeError("raw provider response and private key"),
    ):
        response = _EndpointClient(voice_settings()).post(
            "/webhooks/elevenlabs/answer",
            headers=answer_headers(),
            json={"question": "Explain this", "language": "en"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "answer": safe_message(UserMessageCode.PROCESSING_FAILED)
    }
    assert "raw provider response" not in response.text
    assert GOOGLE_KEY not in response.text


def test_answer_calls_are_serialized_within_process() -> None:
    state_lock = threading.Lock()
    active_calls = 0
    max_active_calls = 0

    def slow_answer(*_args) -> SimpleNamespace:
        nonlocal active_calls, max_active_calls
        with state_lock:
            active_calls += 1
            max_active_calls = max(max_active_calls, active_calls)
        time.sleep(0.03)
        with state_lock:
            active_calls -= 1
        return SimpleNamespace(plain_text="safe answer")

    client = _EndpointClient(voice_settings())
    with patch("nuskha_samjho.voice_api.analyze_text", side_effect=slow_answer):
        with ThreadPoolExecutor(max_workers=4) as executor:
            responses = list(
                executor.map(
                    lambda _: client.post(
                        "/webhooks/elevenlabs/answer",
                        headers=answer_headers(),
                        json={"question": "Explain this", "language": "en"},
                    ),
                    range(4),
                )
            )

    assert all(response.status_code == 200 for response in responses)
    assert max_active_calls == 1


def test_answer_endpoint_is_rate_limited_per_client() -> None:
    app = create_app(voice_settings())
    middleware = app.user_middleware[0].kwargs["dispatch"]

    async def call_next(_request):
        return Response("ok")

    responses = [
        asyncio.run(
            middleware(
                _request("POST", "/webhooks/elevenlabs/answer"), call_next
            )
        )
        for _ in range(11)
    ]

    assert all(response.status_code == 200 for response in responses[:10])
    assert responses[10].status_code == 429
    assert json.loads(responses[10].body) == {
        "detail": "Too many requests. Try again later."
    }
    assert responses[10].headers["retry-after"] == "60"


def _mock_token_client(
    payload: dict | None = None,
    error: Exception | None = None,
    *,
    response_headers: dict | None = None,
    response_chunks: list[bytes] | None = None,
):
    response = MagicMock()
    response_payload = payload or {
        "token": "temporary-webrtc-token",
        "conversation_id": "conversation-test-id",
    }
    response.headers = response_headers or {}
    response.iter_bytes.return_value = response_chunks or [
        json.dumps(response_payload).encode("utf-8")
    ]
    response.raise_for_status.side_effect = error
    if error is None:
        response.raise_for_status.return_value = None
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    client = MagicMock()
    client.stream.return_value = response
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    return client


def test_voice_session_fetches_webrtc_token_server_side() -> None:
    client_mock = _mock_token_client()
    with patch("nuskha_samjho.voice_api.httpx.Client", return_value=client_mock) as factory:
        response = _EndpointClient(voice_settings()).get(
            "/api/voice/session", headers=session_headers()
        )

    assert response.status_code == 200
    assert response.json() == {
        "token": "temporary-webrtc-token",
        "conversation_id": "conversation-test-id",
    }
    factory.assert_called_once()
    kwargs = factory.call_args.kwargs
    timeout = kwargs["timeout"]
    assert timeout.connect == 3.0
    assert timeout.read == 8.0
    client_mock.stream.assert_called_once_with(
        "GET",
        "https://api.elevenlabs.io/v1/convai/conversation/token",
        params={"agent_id": "agent-test-id"},
        headers={"xi-api-key": ELEVENLABS_KEY},
    )
    assert ELEVENLABS_KEY not in response.text


def test_voice_session_hides_elevenlabs_failures_and_credentials() -> None:
    client_mock = _mock_token_client(
        error=httpx.ConnectError(f"private token and {ELEVENLABS_KEY}")
    )
    with patch("nuskha_samjho.voice_api.httpx.Client", return_value=client_mock):
        response = _EndpointClient(voice_settings()).get(
            "/api/voice/session", headers=session_headers()
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Voice session could not be started."}
    assert ELEVENLABS_KEY not in response.text
    assert "private token" not in response.text


@pytest.mark.parametrize(
    "client_mock",
    [
        _mock_token_client(response_headers={"content-length": str(_MAX_TOKEN_RESPONSE_BYTES + 1)}),
        _mock_token_client(response_chunks=[b"x" * (_MAX_TOKEN_RESPONSE_BYTES + 1)]),
    ],
)
def test_voice_session_rejects_oversized_token_response(client_mock) -> None:
    with patch("nuskha_samjho.voice_api.httpx.Client", return_value=client_mock):
        response = _EndpointClient(voice_settings()).get(
            "/api/voice/session", headers=session_headers()
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Voice session could not be started."}
    assert ELEVENLABS_KEY not in response.text


@pytest.mark.parametrize(
    "settings",
    [
        voice_settings(elevenlabs_api_key=None),
        voice_settings(elevenlabs_agent_id=None),
    ],
)
def test_voice_session_requires_server_side_key_and_agent(settings: Settings) -> None:
    with patch("nuskha_samjho.voice_api.httpx.Client") as client_factory:
        response = _EndpointClient(settings).get(
            "/api/voice/session", headers=session_headers()
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Voice session could not be started."}
    client_factory.assert_not_called()


def test_voice_session_endpoint_is_rate_limited_per_client() -> None:
    app = create_app(voice_settings())
    middleware = app.user_middleware[0].kwargs["dispatch"]

    async def call_next(_request):
        return Response("ok")

    responses = [
        asyncio.run(
            middleware(_request("GET", "/api/voice/session"), call_next)
        )
        for _ in range(6)
    ]

    assert all(response.status_code == 200 for response in responses[:5])
    assert responses[5].status_code == 429
    assert json.loads(responses[5].body) == {
        "detail": "Too many requests. Try again later."
    }
