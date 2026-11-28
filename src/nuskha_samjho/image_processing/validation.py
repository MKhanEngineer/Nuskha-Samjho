"""In-memory validation for uploaded prescription images."""

from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

logger = logging.getLogger(__name__)

from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.domain.models import PrescriptionRequest

_MEDIA_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_MAX_IMAGE_PIXELS = 40_000_000
_MAX_IMAGE_SIDE = 1600
_MIN_IMAGE_SIDE = 200
_MIN_SHARPNESS_SCORE = 350.0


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
    data, media_type = _downscale_image(data, media_type)
    _require_readable_image(data)
    return PrescriptionRequest(image_bytes=data, media_type=media_type, language=language)


def _require_readable_image(data: bytes) -> None:
    with Image.open(BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image).convert("L")
        if min(image.size) < _MIN_IMAGE_SIDE:
            logger.warning("Rejected image: min_side=%s threshold=%s", min(image.size), _MIN_IMAGE_SIDE)
            raise SafeApplicationError(UserMessageCode.UNREADABLE_IMAGE)
        image.thumbnail((800, 800))
        score = ImageStat.Stat(image.filter(ImageFilter.FIND_EDGES)).var[0]
        if score < _MIN_SHARPNESS_SCORE:
            logger.warning("Rejected blurry image: sharpness=%.2f threshold=%.2f", score, _MIN_SHARPNESS_SCORE)
            raise SafeApplicationError(UserMessageCode.UNREADABLE_IMAGE)


def _downscale_image(data: bytes, media_type: str) -> tuple[bytes, str]:
    with Image.open(BytesIO(data)) as image:
        image_format = (image.format or "").upper()
        image = ImageOps.exif_transpose(image)
        if max(image.size) <= _MAX_IMAGE_SIDE:
            return data, media_type
        resized = image.copy()
        resized.thumbnail((_MAX_IMAGE_SIDE, _MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
        output = BytesIO()
        save_kwargs = {}
        if image_format == "JPEG":
            if resized.mode not in {"RGB", "L"}:
                resized = resized.convert("RGB")
            save_kwargs["quality"] = 95
        elif image_format == "WEBP":
            save_kwargs["quality"] = 95
        resized.save(output, format=image_format, **save_kwargs)
        return output.getvalue(), _MEDIA_TYPES[image_format]
