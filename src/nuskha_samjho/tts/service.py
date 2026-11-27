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

    model_id = settings.elevenlabs_model_id
    # Multilingual v2 does not support Urdu or Pashto. Keep existing local
    # configs working by selecting v4 for these requested languages.
    if language_code in {"ur", "ps"} and model_id == "eleven_multilingual_v2":
        model_id = "eleven_v4"

    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
        },
    }
    # Eleven Multilingual v2 detects language from the text and rejects the
    # language_code request field. Other supported models may use the hint.
    if language_code is not None and model_id != "eleven_multilingual_v2":
        payload["language_code"] = language_code

    try:
        with httpx.Client(timeout=settings.elevenlabs_timeout_seconds) as client:
            response = client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            audio = response.content
            if not _contains_valid_mp3_frame(audio):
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


def _contains_valid_mp3_frame(audio: bytes) -> bool:
    """Check for a structurally valid MPEG audio frame in an MP3 response."""
    if len(audio) < 4:
        return False

    offset = 0
    if audio.startswith(b"ID3"):
        if len(audio) < 10:
            return False
        size_bytes = audio[6:10]
        if any(byte & 0x80 for byte in size_bytes):
            return False
        tag_size = (
            (size_bytes[0] << 21)
            | (size_bytes[1] << 14)
            | (size_bytes[2] << 7)
            | size_bytes[3]
        )
        footer_size = 10 if audio[3] == 4 and audio[5] & 0x10 else 0
        offset = 10 + tag_size + footer_size

    if len(audio) < offset + 4:
        return False
    header = int.from_bytes(audio[offset : offset + 4], "big")
    version = (header >> 19) & 0b11
    layer = (header >> 17) & 0b11
    bitrate_index = (header >> 12) & 0b1111
    sample_index = (header >> 10) & 0b11
    padding = (header >> 9) & 1
    if (
        header >> 21 != 0x7FF
        or version == 0b01
        or layer == 0
        or bitrate_index in {0, 0b1111}
        or sample_index == 0b11
    ):
        return False

    mpeg1_bitrates = {
        1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0),
        2: (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 0),
        3: (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448, 0),
    }
    mpeg2_bitrates = {
        1: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0),
        2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0),
        3: (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256, 0),
    }
    bitrate = (mpeg1_bitrates if version == 0b11 else mpeg2_bitrates)[layer][bitrate_index]
    sample_rate = (44_100, 48_000, 32_000)[sample_index]
    if version == 0b10:
        sample_rate //= 2
    elif version == 0b00:
        sample_rate //= 4

    if layer == 0b11:
        frame_size = ((12 * bitrate * 1000 // sample_rate) + padding) * 4
    else:
        coefficient = 144 if version == 0b11 or layer == 0b10 else 72
        frame_size = coefficient * bitrate * 1000 // sample_rate + padding
    return len(audio) >= offset + frame_size
