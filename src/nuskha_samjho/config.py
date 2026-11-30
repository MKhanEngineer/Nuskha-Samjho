"""Environment settings for Gemini analysis and optional ElevenLabs speech."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    google_api_key: str | None = field(default=None, repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: tuple[str, ...] = (
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
    )
    gemini_timeout_seconds: int = 60
    max_upload_size_mb: int = 10
    help_text_chars: int = 4000
    elevenlabs_api_key: str | None = field(default=None, repr=False)
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    elevenlabs_model_id: str = "eleven_v4"
    elevenlabs_timeout_seconds: int = 30
    elevenlabs_agent_id: str | None = None
    elevenlabs_webhook_token: str | None = field(default=None, repr=False)
    voice_session_token: str | None = field(default=None, repr=False)

    def require_google_api_key(self) -> str:
        if not self.google_api_key:
            from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
            raise SafeApplicationError(UserMessageCode.PROVIDER_UNAVAILABLE)
        return self.google_api_key

    def require_elevenlabs_api_key(self) -> str:
        if not self.elevenlabs_api_key:
            from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
            raise SafeApplicationError(UserMessageCode.TTS_UNAVAILABLE)
        return self.elevenlabs_api_key


def load_settings(environ: Mapping[str, str] | None = None, secrets: Mapping[str, object] | None = None) -> Settings:
    if environ is None:
        load_dotenv(dotenv_path=Path.cwd() / ".env", override=False)
        values = os.environ
    else:
        values = environ
    secrets = secrets or {}
    google_key = values.get("GOOGLE_API_KEY") or secrets.get("GOOGLE_API_KEY")
    if google_key is not None and not isinstance(google_key, str):
        raise ValueError("GOOGLE_API_KEY must be a string.")
    google_key = google_key.strip() or None if isinstance(google_key, str) else None
    model = values.get("NUSKHA_GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if not model:
        raise ValueError("NUSKHA_GEMINI_MODEL must not be empty.")
    fallback_raw = values.get(
        "NUSKHA_GEMINI_FALLBACK_MODELS",
        "gemini-3.5-flash-lite,gemini-flash-lite-latest,gemini-flash-latest",
    )
    fallback_models = tuple(
        item.strip() for item in fallback_raw.split(",") if item.strip()
    )
    gemini_timeout = _integer(values, "NUSKHA_GEMINI_TIMEOUT_SECONDS", 60, 1, 300)
    help_text_chars = _integer(values, "NUSKHA_HELP_TEXT_CHARS", 4000, 1, 4000)
    key = values.get("ELEVENLABS_API_KEY") or secrets.get("ELEVENLABS_API_KEY")
    if key is not None and not isinstance(key, str):
        raise ValueError("ELEVENLABS_API_KEY must be a string.")
    voice = values.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM").strip()
    tts_model = values.get("ELEVENLABS_MODEL_ID", "eleven_v4").strip()
    timeout = _integer(values, "ELEVENLABS_TIMEOUT_SECONDS", 30, 5, 120)
    size = _integer(values, "NUSKHA_MAX_UPLOAD_SIZE_MB", 10, 1, 25)
    agent_id = _optional_string(values, secrets, "NUSKHA_ELEVENLABS_AGENT_ID")
    webhook_token = _optional_string(values, secrets, "NUSKHA_ELEVENLABS_WEBHOOK_TOKEN")
    voice_session_token = _optional_string(values, secrets, "NUSKHA_VOICE_SESSION_TOKEN")
    return Settings(
        google_api_key=google_key,
        gemini_model=model,
        gemini_fallback_models=fallback_models,
        gemini_timeout_seconds=gemini_timeout,
        max_upload_size_mb=size,
        help_text_chars=help_text_chars,
        elevenlabs_api_key=key.strip() or None if isinstance(key, str) else None,
        elevenlabs_voice_id=voice,
        elevenlabs_model_id=tts_model,
        elevenlabs_timeout_seconds=timeout,
        elevenlabs_agent_id=agent_id,
        elevenlabs_webhook_token=webhook_token,
        voice_session_token=voice_session_token,
    )


def _optional_string(
    environ: Mapping[str, str], secrets: Mapping[str, object], name: str
) -> str | None:
    value = environ.get(name) or secrets.get(name)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{name} must be a string.")
    return value.strip() or None if isinstance(value, str) else None


def _integer(values: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(values.get(name, default))
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer from {low} to {high}.") from None
    if not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}.")
    return value
