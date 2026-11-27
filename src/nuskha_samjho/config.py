"""Safe, explicit settings loading for the Google Gemini integration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from dotenv import load_dotenv

from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode


@dataclass(frozen=True)
class Settings:
    """Runtime settings; repr intentionally omits API credentials."""

    google_api_key: str | None = field(default=None, repr=False)
    gemini_model: str = "gemini-3.8-flash"
    timeout_seconds: int = 60
    max_retries: int = 1
    max_upload_size_mb: int = 10
    elevenlabs_api_key: str | None = field(default=None, repr=False)
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    elevenlabs_model_id: str = "eleven_v3"
    elevenlabs_timeout_seconds: int = 30

    def require_google_api_key(self) -> str:
        """Return the configured credential or fail with a safe message."""

        if not self.google_api_key:
            raise SafeApplicationError(UserMessageCode.PROVIDER_UNAVAILABLE)
        return self.google_api_key

    def require_elevenlabs_api_key(self) -> str:
        """Return the ElevenLabs credential or fail with a safe message."""

        if not self.elevenlabs_api_key:
            raise SafeApplicationError(UserMessageCode.TTS_UNAVAILABLE)
        return self.elevenlabs_api_key


def load_settings(
    environ: Mapping[str, str] | None = None,
    secrets: Mapping[str, object] | None = None,
) -> Settings:
    """Load settings from environment variables, then an optional secrets map.

    Environment values take precedence. This function never prints or logs
    settings, and the credential is excluded from the Settings repr.
    """

    if environ is None:
        load_dotenv(dotenv_path=Path.cwd() / ".env", override=False)
        values = os.environ
    else:
        values = environ
    secret_values = {} if secrets is None else secrets
    api_key = values.get("GOOGLE_API_KEY") or secret_values.get("GOOGLE_API_KEY")
    if api_key is not None and not isinstance(api_key, str):
        raise ValueError("GOOGLE_API_KEY must be a string.")
    normalized_key = api_key.strip() if isinstance(api_key, str) else None

    model = values.get("NUSKHA_GEMINI_MODEL", "gemini-3.8-flash").strip()
    if not model:
        raise ValueError("NUSKHA_GEMINI_MODEL must not be empty.")

    elevenlabs_key = values.get("ELEVENLABS_API_KEY") or secret_values.get("ELEVENLABS_API_KEY")
    if elevenlabs_key is not None and not isinstance(elevenlabs_key, str):
        raise ValueError("ELEVENLABS_API_KEY must be a string.")
    normalized_elevenlabs_key = elevenlabs_key.strip() if isinstance(elevenlabs_key, str) else None

    elevenlabs_voice = values.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM").strip()
    elevenlabs_model = values.get("ELEVENLABS_MODEL_ID", "eleven_v3").strip()

    return Settings(
        google_api_key=normalized_key or None,
        gemini_model=model,
        timeout_seconds=_read_int(values, "NUSKHA_GEMINI_TIMEOUT_SECONDS", 60, 1, 300),
        max_retries=_read_int(values, "NUSKHA_GEMINI_MAX_RETRIES", 1, 0, 3),
        max_upload_size_mb=_read_int(values, "NUSKHA_MAX_UPLOAD_SIZE_MB", 10, 1, 25),
        elevenlabs_api_key=normalized_elevenlabs_key or None,
        elevenlabs_voice_id=elevenlabs_voice,
        elevenlabs_model_id=elevenlabs_model,
        elevenlabs_timeout_seconds=_read_int(values, "ELEVENLABS_TIMEOUT_SECONDS", 30, 5, 120),
    )


def _read_int(
    values: Mapping[str, str],
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    raw_value = values.get(key)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be an integer from {minimum} to {maximum}.") from None
    if not minimum <= value <= maximum:
        raise ValueError(f"{key} must be an integer from {minimum} to {maximum}.")
    return value
