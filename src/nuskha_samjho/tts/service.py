"""ElevenLabs text-to-speech for prescription explanations.

Sends only the already-validated explanation text to the ElevenLabs API.
Image bytes and raw prescription content are never sent to this service.
"""

from __future__ import annotations

import httpx
from typing import Literal

from nuskha_samjho.config import Settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode

_BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"


def synthesize_speech(
    text: str,
    settings: Settings,
    language_code: Literal["ur", "ps"] | None = None,
) -> bytes:
    """Convert explanation text to MP3 audio via the ElevenLabs REST API.

    Returns raw MP3 bytes on success. Raises SafeApplicationError with a
    stable user-facing code on any failure.  Never logs or exposes the API
    key, raw HTTP response body, or prescription content.
    """

    if not text or not text.strip():
        raise SafeApplicationError(UserMessageCode.TTS_FAILED)

    api_key = settings.require_elevenlabs_api_key()
    url = f"{_BASE_URL}/{settings.elevenlabs_voice_id}"

    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    payload = {
        "text": text,
        "model_id": settings.elevenlabs_model_id,
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
        },
    }
    if language_code is not None:
        payload["language_code"] = language_code

    try:
        with httpx.Client(timeout=settings.elevenlabs_timeout_seconds) as client:
            response = client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            audio = response.content
            if not audio:
                raise SafeApplicationError(UserMessageCode.TTS_FAILED)
            return audio
    except SafeApplicationError:
        raise
    except httpx.TimeoutException:
        raise SafeApplicationError(UserMessageCode.TTS_UNAVAILABLE) from None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise SafeApplicationError(UserMessageCode.TTS_RATE_LIMITED) from None
        if exc.response.status_code in {401, 403}:
            raise SafeApplicationError(UserMessageCode.TTS_UNAVAILABLE) from None
        raise SafeApplicationError(UserMessageCode.TTS_FAILED) from None
    except (httpx.RequestError, OSError):
        raise SafeApplicationError(UserMessageCode.TTS_UNAVAILABLE) from None
