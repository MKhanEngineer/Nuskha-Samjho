"""In-memory upload validation across supported image formats and failures."""

from io import BytesIO

import pytest
from PIL import Image

from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.image_processing.validation import validate_upload


def image_bytes(image_format: str) -> bytes:
    stream = BytesIO()
    Image.new("RGB", (3, 3), "white").save(stream, format=image_format)
    return stream.getvalue()


@pytest.mark.parametrize(
    ("image_format", "media_type"),
    [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")],
)
def test_accepts_supported_decodable_image_formats(image_format: str, media_type: str) -> None:
    request = validate_upload(image_bytes(image_format), "ur")

    assert request.media_type == media_type
    assert request.language == "ur"


@pytest.mark.parametrize("data", [b"", b"not an image", b"\x89PNG\r\n\x1a\ntruncated"])
def test_rejects_empty_unsupported_and_corrupt_uploads(data: bytes) -> None:
    with pytest.raises(SafeApplicationError) as error:
        validate_upload(data, "ps")

    assert error.value.code is UserMessageCode.INVALID_UPLOAD


def test_rejects_upload_over_configured_size_limit() -> None:
    with pytest.raises(SafeApplicationError) as error:
        validate_upload(b"x" * (1024 * 1024 + 1), "ur", max_size_mb=1)

    assert error.value.code is UserMessageCode.INVALID_UPLOAD


def test_rejects_image_over_pixel_limit(monkeypatch) -> None:
    monkeypatch.setattr("nuskha_samjho.image_processing.validation._MAX_IMAGE_PIXELS", 4)

    with pytest.raises(SafeApplicationError) as error:
        validate_upload(image_bytes("PNG"), "ur")

    assert error.value.code is UserMessageCode.INVALID_UPLOAD
