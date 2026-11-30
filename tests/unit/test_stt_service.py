"""Unit tests for ElevenLabs Scribe STT with mocked HTTP responses."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from nuskha_samjho.config import Settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.stt.service import transcribe_speech


def stt_settings(**overrides) -> Settings:
    values = {"elevenlabs_api_key": "test-elevenlabs-key", "elevenlabs_timeout_seconds": 10}
    values.update(overrides)
    return Settings(**values)


@pytest.mark.parametrize("language_code", ["en", "ur", "ps"])
def test_transcribe_speech_sends_recording_and_selected_language(language_code: str) -> None:
    response = MagicMock()
    response.json.return_value = {"text": "  What does this mean?  "}
    response.raise_for_status = MagicMock()

    with patch("nuskha_samjho.stt.service.httpx.Client") as mock_client:
        client = MagicMock()
        client.post.return_value = response
        client.__enter__ = MagicMock(return_value=client)
        client.__exit__ = MagicMock(return_value=False)
        mock_client.return_value = client

        transcript = transcribe_speech(b"wav-bytes", stt_settings(), language_code)

    assert transcript == "What does this mean?"
    client.post.assert_called_once()
    args, kwargs = client.post.call_args
    assert args[0] == "https://api.elevenlabs.io/v1/speech-to-text"
    assert kwargs["headers"]["xi-api-key"] == "test-elevenlabs-key"
    assert kwargs["data"] == {"model_id": "scribe_v3", "language_code": language_code}
    assert kwargs["files"]["file"] == ("recording.wav", b"wav-bytes", "audio/wav")
    assert "test-elevenlabs-key" not in repr(transcript)


def test_missing_key_returns_safe_stt_error() -> None:
    with pytest.raises(SafeApplicationError) as exc_info:
        transcribe_speech(b"wav-bytes", stt_settings(elevenlabs_api_key=None), "en")

    assert exc_info.value.code is UserMessageCode.STT_UNAVAILABLE
    assert "test-elevenlabs-key" not in str(exc_info.value)


def test_empty_recording_returns_safe_stt_error() -> None:
    with pytest.raises(SafeApplicationError) as exc_info:
        transcribe_speech(b"", stt_settings(), "en")

    assert exc_info.value.code is UserMessageCode.STT_FAILED


@pytest.mark.parametrize(
    ("status_code", "expected_code"),
    [
        (401, UserMessageCode.STT_UNAVAILABLE),
        (429, UserMessageCode.STT_RATE_LIMITED),
        (500, UserMessageCode.STT_FAILED),
    ],
)
def test_http_status_errors_map_to_safe_stt_errors(
    status_code: int, expected_code: UserMessageCode
) -> None:
    response = MagicMock()
    response.status_code = status_code
    error = httpx.HTTPStatusError("private response", request=MagicMock(), response=response)

    with patch("nuskha_samjho.stt.service.httpx.Client") as mock_client:
        client = MagicMock()
        client.post.return_value.raise_for_status.side_effect = error
        client.__enter__ = MagicMock(return_value=client)
        client.__exit__ = MagicMock(return_value=False)
        mock_client.return_value = client

        with pytest.raises(SafeApplicationError) as exc_info:
            transcribe_speech(b"wav-bytes", stt_settings(), "en")

    assert exc_info.value.code is expected_code
    assert "private response" not in str(exc_info.value)


def test_connection_error_maps_to_unavailable() -> None:
    with patch("nuskha_samjho.stt.service.httpx.Client") as mock_client:
        client = MagicMock()
        client.post.side_effect = httpx.ConnectError("private connection details")
        client.__enter__ = MagicMock(return_value=client)
        client.__exit__ = MagicMock(return_value=False)
        mock_client.return_value = client

        with pytest.raises(SafeApplicationError) as exc_info:
            transcribe_speech(b"wav-bytes", stt_settings(), "en")

    assert exc_info.value.code is UserMessageCode.STT_UNAVAILABLE
    assert "private connection details" not in str(exc_info.value)


def test_missing_transcript_text_maps_to_failed() -> None:
    response = MagicMock()
    response.json.return_value = {"text": "  "}
    response.raise_for_status = MagicMock()

    with patch("nuskha_samjho.stt.service.httpx.Client") as mock_client:
        client = MagicMock()
        client.post.return_value = response
        client.__enter__ = MagicMock(return_value=client)
        client.__exit__ = MagicMock(return_value=False)
        mock_client.return_value = client

        with pytest.raises(SafeApplicationError) as exc_info:
            transcribe_speech(b"wav-bytes", stt_settings(), "en")

    assert exc_info.value.code is UserMessageCode.STT_FAILED
