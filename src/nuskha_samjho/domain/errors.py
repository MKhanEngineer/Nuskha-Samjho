"""Stable, content-free application errors for user-facing failures."""

from __future__ import annotations

from enum import StrEnum


class UserMessageCode(StrEnum):
    """Stable categories the interface can turn into short safe messages."""

    SUCCESS = "success"
    PARTIAL_UNCERTAINTY = "partial_uncertainty"
    INVALID_UPLOAD = "invalid_upload"
    UNREADABLE_IMAGE = "unreadable_image"
    NOT_PRESCRIPTION = "not_prescription"
    MULTIPLE_PRESCRIPTIONS = "multiple_prescriptions"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    RATE_LIMITED = "rate_limited"
    MODEL_OUTPUT_INVALID = "model_output_invalid"
    LANGUAGE_UNAVAILABLE = "language_unavailable"
    PROCESSING_FAILED = "processing_failed"
    CONTENT_UNAVAILABLE = "content_unavailable"
    TTS_UNAVAILABLE = "tts_unavailable"
    TTS_RATE_LIMITED = "tts_rate_limited"
    TTS_FAILED = "tts_failed"
    STT_UNAVAILABLE = "stt_unavailable"
    STT_RATE_LIMITED = "stt_rate_limited"
    STT_FAILED = "stt_failed"


_SAFE_MESSAGES: dict[UserMessageCode, str] = {
    UserMessageCode.SUCCESS: "The prescription was processed.",
    UserMessageCode.PARTIAL_UNCERTAINTY: "Some details need confirmation.",
    UserMessageCode.INVALID_UPLOAD: "Choose a supported prescription image and try again.",
    UserMessageCode.UNREADABLE_IMAGE: "The image could not be read safely. Try a clearer photo.",
    UserMessageCode.NOT_PRESCRIPTION: "This image does not appear to show a prescription.",
    UserMessageCode.MULTIPLE_PRESCRIPTIONS: "Submit one prescription at a time.",
    UserMessageCode.PROVIDER_UNAVAILABLE: "The explanation service is temporarily unavailable. Try again later.",
    UserMessageCode.RATE_LIMITED: "The explanation service is busy. Wait a moment and try again.",
    UserMessageCode.MODEL_OUTPUT_INVALID: "The result could not be checked safely. Try again.",
    UserMessageCode.LANGUAGE_UNAVAILABLE: "An explanation in the selected language is unavailable right now.",
    UserMessageCode.PROCESSING_FAILED: "The prescription could not be processed safely. Try again.",
    UserMessageCode.CONTENT_UNAVAILABLE: "That request could not be completed safely. Try a different question.",
    UserMessageCode.TTS_UNAVAILABLE: "The voice service is temporarily unavailable. Try again later.",
    UserMessageCode.TTS_RATE_LIMITED: "The voice service is busy. Wait a moment and try again.",
    UserMessageCode.TTS_FAILED: "The explanation could not be read aloud. Try again.",
    UserMessageCode.STT_UNAVAILABLE: "Voice transcription is temporarily unavailable. Try again later.",
    UserMessageCode.STT_RATE_LIMITED: "Voice transcription is busy. Wait a moment and try again.",
    UserMessageCode.STT_FAILED: "The recording could not be transcribed. Try recording again or type your question.",
}


class SafeApplicationError(Exception):
    """An error whose public text contains no provider or prescription data."""

    def __init__(self, code: UserMessageCode) -> None:
        self.code = code
        super().__init__(_SAFE_MESSAGES[code])


def safe_message(code: UserMessageCode) -> str:
    """Return the fixed, user-safe message associated with a result code."""

    return _SAFE_MESSAGES[code]
