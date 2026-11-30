"""Unit tests for ElevenLabs TTS integration with mocked HTTP responses."""

from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest

from nuskha_samjho.config import Settings, load_settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.tts.service import synthesize_speech


def tts_settings(**overrides) -> Settings:
    """Return Settings with a test ElevenLabs key and optional overrides."""
    defaults = {
        "elevenlabs_api_key": "test-elevenlabs-key",
        "elevenlabs_voice_id": "test-voice-id",
        "elevenlabs_model_id": "eleven_v3",
        "elevenlabs_timeout_seconds": 10,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def mp3_frame() -> bytes:
    """Small structurally valid MPEG-1 Layer III frame for mocked responses."""
    return b"\xff\xfb\x90\x64" + bytes(413)


# ── Happy path ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("language_code", ["en", "ur", "ps"])
def test_synthesize_returns_audio_bytes_on_success(language_code: str) -> None:
    fake_audio = mp3_frame()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = fake_audio
    mock_response.raise_for_status = MagicMock()

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        result = synthesize_speech(
            "ایک گولی صبح لیں", tts_settings(), language_code=language_code
        )

    assert result == fake_audio
    client_instance.post.assert_called_once()
    call_kwargs = client_instance.post.call_args
    assert "test-voice-id" in call_kwargs[0][0]
    assert call_kwargs[1]["headers"]["xi-api-key"] == "test-elevenlabs-key"
    assert call_kwargs[1]["json"]["text"] == "ایک گولی صبح لیں"
    assert call_kwargs[1]["json"]["model_id"] == "eleven_v3"
    assert call_kwargs[1]["json"]["language_code"] == language_code


def test_synthesize_sends_correct_voice_and_model_settings() -> None:
    mock_response = MagicMock()
    mock_response.content = mp3_frame()
    mock_response.raise_for_status = MagicMock()

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        synthesize_speech("test", tts_settings(
            elevenlabs_voice_id="custom-voice",
            elevenlabs_model_id="eleven_turbo_v2",
        ))

    url = client_instance.post.call_args[0][0]
    payload = client_instance.post.call_args[1]["json"]
    assert "custom-voice" in url
    assert payload["model_id"] == "eleven_turbo_v2"
    assert "voice_settings" in payload


@pytest.mark.parametrize("language_code", ["ur", "ps"])
def test_legacy_multilingual_v2_config_uses_v4_for_urdu_and_pashto(language_code: str) -> None:
    mock_response = MagicMock()
    mock_response.content = mp3_frame()
    mock_response.raise_for_status = MagicMock()
    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client = MagicMock()
        client.post.return_value = mock_response
        client.__enter__ = MagicMock(return_value=client)
        client.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client
        synthesize_speech(
            "synthetic test", tts_settings(elevenlabs_model_id="eleven_multilingual_v2"),
            language_code=language_code,
        )
    payload = client.post.call_args.kwargs["json"]
    assert payload["model_id"] == "eleven_v4"
    assert payload["language_code"] == language_code


# ── Missing key ─────────────────────────────────────────────────────────────


def test_synthesize_raises_tts_unavailable_without_api_key() -> None:
    settings = Settings(elevenlabs_api_key=None)

    with pytest.raises(SafeApplicationError) as exc_info:
        synthesize_speech("text", settings)

    assert exc_info.value.code is UserMessageCode.TTS_UNAVAILABLE
    assert "ELEVENLABS" not in str(exc_info.value)


# ── Empty / blank text ──────────────────────────────────────────────────────


@pytest.mark.parametrize("text", ["", "   ", None])
def test_synthesize_rejects_empty_or_blank_text(text: str | None) -> None:
    with pytest.raises(SafeApplicationError) as exc_info:
        synthesize_speech(text, tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_FAILED


# ── HTTP error handling ─────────────────────────────────────────────────────


def test_timeout_maps_to_tts_unavailable() -> None:
    import httpx

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.side_effect = httpx.ReadTimeout("timed out")
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_UNAVAILABLE


def test_rate_limit_429_maps_to_tts_rate_limited() -> None:
    import httpx

    mock_response = MagicMock()
    mock_response.status_code = 429

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "rate limited", request=MagicMock(), response=mock_response,
        )
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_RATE_LIMITED


def test_auth_401_maps_to_tts_unavailable() -> None:
    import httpx

    mock_response = MagicMock()
    mock_response.status_code = 401

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "unauthorized", request=MagicMock(), response=mock_response,
        )
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_UNAVAILABLE


def test_server_error_500_maps_to_tts_failed() -> None:
    import httpx

    mock_response = MagicMock()
    mock_response.status_code = 500

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "server error", request=MagicMock(), response=mock_response,
        )
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_FAILED


def test_connection_error_maps_to_tts_unavailable() -> None:
    import httpx

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.side_effect = httpx.ConnectError("connection refused")
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_UNAVAILABLE


# ── Empty response body ────────────────────────────────────────────────────


def test_empty_response_body_maps_to_tts_failed() -> None:
    mock_response = MagicMock()
    mock_response.content = b""
    mock_response.raise_for_status = MagicMock()

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_FAILED


def test_non_mp3_success_body_maps_to_tts_failed() -> None:
    mock_response = MagicMock()
    mock_response.content = b"<html>not an audio response</html>"
    mock_response.raise_for_status = MagicMock()

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    assert exc_info.value.code is UserMessageCode.TTS_FAILED


# ── Credential safety ──────────────────────────────────────────────────────


def test_settings_repr_redacts_elevenlabs_key() -> None:
    settings = load_settings(environ={"ELEVENLABS_API_KEY": "secret-elevenlabs-key"})

    assert "secret-elevenlabs-key" not in repr(settings)


def test_error_messages_do_not_leak_credentials_or_provider_details() -> None:
    import httpx

    mock_response = MagicMock()
    mock_response.status_code = 403

    with patch("nuskha_samjho.tts.service.httpx.Client") as MockClient:
        client_instance = MagicMock()
        client_instance.post.return_value = mock_response
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "forbidden: invalid key test-elevenlabs-key",
            request=MagicMock(),
            response=mock_response,
        )
        client_instance.__enter__ = MagicMock(return_value=client_instance)
        client_instance.__exit__ = MagicMock(return_value=False)
        MockClient.return_value = client_instance

        with pytest.raises(SafeApplicationError) as exc_info:
            synthesize_speech("text", tts_settings())

    error_text = str(exc_info.value)
    assert "test-elevenlabs-key" not in error_text
    assert "forbidden" not in error_text
    assert "elevenlabs" not in error_text.lower()


# ── Config loading ──────────────────────────────────────────────────────────


def test_load_settings_reads_elevenlabs_config_from_env() -> None:
    settings = load_settings(environ={
        "ELEVENLABS_API_KEY": "env-key",
        "ELEVENLABS_VOICE_ID": "custom-voice",
        "ELEVENLABS_MODEL_ID": "eleven_turbo_v2",
        "ELEVENLABS_TIMEOUT_SECONDS": "45",
    })

    assert settings.elevenlabs_api_key == "env-key"
    assert settings.elevenlabs_voice_id == "custom-voice"
    assert settings.elevenlabs_model_id == "eleven_turbo_v2"
    assert settings.elevenlabs_timeout_seconds == 45


def test_load_settings_reads_elevenlabs_key_from_secrets_fallback() -> None:
    settings = load_settings(
        environ={},
        secrets={"ELEVENLABS_API_KEY": "secret-key"},
    )

    assert settings.elevenlabs_api_key == "secret-key"


def test_load_settings_uses_elevenlabs_defaults_without_config() -> None:
    settings = load_settings(environ={})

    assert settings.elevenlabs_api_key is None
    assert settings.elevenlabs_voice_id == "21m00Tcm4TlvDq8ikWAM"
    assert settings.elevenlabs_model_id == "eleven_v4"
    assert settings.elevenlabs_timeout_seconds == 30
