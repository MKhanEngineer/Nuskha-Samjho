"""Tests for environment-based settings and secret handling."""

import pytest

from nuskha_samjho.config import load_settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode


def test_load_settings_uses_safe_defaults_without_a_credential() -> None:
    settings = load_settings(environ={})

    assert settings.google_api_key is None
    assert settings.gemini_model == "gemini-3.8-flash"
    assert settings.timeout_seconds == 60
    assert settings.max_retries == 1
    assert settings.max_upload_size_mb == 10


def test_load_settings_reads_overrides_and_streamlit_secret_map() -> None:
    settings = load_settings(
        environ={"NUSKHA_GEMINI_TIMEOUT_SECONDS": "90"},
        secrets={"GOOGLE_API_KEY": "test-key-only"},
    )

    assert settings.timeout_seconds == 90
    assert settings.google_api_key == "test-key-only"


def test_environment_credential_takes_precedence_over_secret_map() -> None:
    settings = load_settings(
        environ={"GOOGLE_API_KEY": "environment-key"},
        secrets={"GOOGLE_API_KEY": "streamlit-key"},
    )

    assert settings.google_api_key == "environment-key"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("NUSKHA_GEMINI_TIMEOUT_SECONDS", "not-a-number"),
        ("NUSKHA_GEMINI_TIMEOUT_SECONDS", "0"),
        ("NUSKHA_GEMINI_MAX_RETRIES", "4"),
        ("NUSKHA_MAX_UPLOAD_SIZE_MB", "26"),
        ("NUSKHA_GEMINI_MODEL", " "),
    ],
)
def test_load_settings_rejects_invalid_values(key: str, value: str) -> None:
    with pytest.raises(ValueError):
        load_settings(environ={key: value})


def test_missing_credential_fails_only_when_requested_and_does_not_leak() -> None:
    settings = load_settings(environ={})

    with pytest.raises(SafeApplicationError) as error:
        settings.require_google_api_key()

    assert error.value.code is UserMessageCode.PROVIDER_UNAVAILABLE
    assert "GOOGLE_API_KEY" not in str(error.value)


def test_settings_repr_redacts_the_credential() -> None:
    settings = load_settings(environ={"GOOGLE_API_KEY": "sentinel-secret-key"})

    assert "sentinel-secret-key" not in repr(settings)


def test_load_settings_reads_elevenlabs_key_from_dotenv(monkeypatch, tmp_path) -> None:
    from pathlib import Path

    (tmp_path / ".env").write_text(
        "ELEVENLABS_API_KEY=dotenv-test-key\nELEVENLABS_MODEL_ID=eleven_v3\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)

    settings = load_settings()

    assert settings.elevenlabs_api_key == "dotenv-test-key"
    assert settings.elevenlabs_model_id == "eleven_v3"
    assert "dotenv-test-key" not in repr(settings)


def test_elevenlabs_default_model_is_selected_language_capable_model() -> None:
    settings = load_settings(environ={})

    assert settings.elevenlabs_model_id == "eleven_v3"
