"""Server-side ElevenLabs Scribe transcription."""

from __future__ import annotations

from typing import Literal

import httpx

from nuskha_samjho.config import Settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode

_TRANSCRIPTION_URL = "https://api.elevenlabs.io/v1/speech-to-text"
_LANGUAGE_CODES = {"en": "en", "ur": "ur", "ps": "ps"}


def transcribe_speech(
    audio: bytes,
    settings: Settings,
    language_code: Literal["en", "ur", "ps"],
) -> str:
    """Transcribe one recorded WAV file with Scribe v3, returning editable text."""
    if not audio:
        raise SafeApplicationError(UserMessageCode.STT_FAILED)
    if not settings.elevenlabs_api_key:
        raise SafeApplicationError(UserMessageCode.STT_UNAVAILABLE)

    try:
        with httpx.Client(timeout=settings.elevenlabs_timeout_seconds) as client:
            response = client.post(
                _TRANSCRIPTION_URL,
                headers={"xi-api-key": settings.elevenlabs_api_key},
                data={"model_id": "scribe_v3", "language_code": _LANGUAGE_CODES[language_code]},
                files={"file": ("recording.wav", audio, "audio/wav")},
            )
            response.raise_for_status()
            payload = response.json()
            transcript = payload.get("text") if isinstance(payload, dict) else None
            if not isinstance(transcript, str) or not transcript.strip():
                raise SafeApplicationError(UserMessageCode.STT_FAILED)
            return transcript.strip()
    except SafeApplicationError:
        raise
    except httpx.TimeoutException:
        raise SafeApplicationError(UserMessageCode.STT_UNAVAILABLE) from None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise SafeApplicationError(UserMessageCode.STT_RATE_LIMITED) from None
        if exc.response.status_code in {401, 403}:
            raise SafeApplicationError(UserMessageCode.STT_UNAVAILABLE) from None
        raise SafeApplicationError(UserMessageCode.STT_FAILED) from None
    except (httpx.RequestError, OSError):
        raise SafeApplicationError(UserMessageCode.STT_UNAVAILABLE) from None
    except (ValueError, TypeError, KeyError):
        raise SafeApplicationError(UserMessageCode.STT_FAILED) from None
