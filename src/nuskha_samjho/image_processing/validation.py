"""In-memory validation for uploaded prescription images."""

from __future__ import annotations

from io import BytesIO

from PIL import Image, UnidentifiedImageError

from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.domain.models import PrescriptionRequest

_MEDIA_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_MAX_IMAGE_PIXELS = 40_000_000


def validate_upload(data: bytes, language: str, max_size_mb: int = 10) -> PrescriptionRequest:
    """Validate and package image bytes without writing them to disk."""
    if not data or len(data) > max_size_mb * 1024 * 1024:
        raise SafeApplicationError(UserMessageCode.INVALID_UPLOAD)
    try:
        with Image.open(BytesIO(data)) as image:
            media_type = _MEDIA_TYPES.get(image.format or "")
            if image.width * image.height > _MAX_IMAGE_PIXELS:
                raise SafeApplicationError(UserMessageCode.INVALID_UPLOAD)
            image.verify()
        with Image.open(BytesIO(data)) as image:
            image.load()
    except (UnidentifiedImageError, OSError, ValueError):
        raise SafeApplicationError(UserMessageCode.INVALID_UPLOAD) from None
    if media_type is None:
        raise SafeApplicationError(UserMessageCode.INVALID_UPLOAD)
    return PrescriptionRequest(image_bytes=data, media_type=media_type, language=language)
