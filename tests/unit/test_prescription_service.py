"""Focused offline checks for image validation and mocked ADK output."""

import json
from types import SimpleNamespace

import pytest
from PIL import Image

from nuskha_samjho.application import service
from nuskha_samjho.config import Settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.image_processing.validation import validate_upload
from tests.fixtures.prescriptions import analysis_payload


def png_bytes() -> bytes:
    from io import BytesIO

    stream = BytesIO()
    Image.new("RGB", (2, 2), "white").save(stream, format="PNG")
    return stream.getvalue()


def test_upload_detects_media_type_and_stays_transient() -> None:
    request = validate_upload(png_bytes(), "ur")
    assert request.media_type == "image/png"
    assert request.language == "ur"
    assert "PK" not in repr(request)


def test_upload_rejects_invalid_bytes() -> None:
    with pytest.raises(SafeApplicationError) as error:
        validate_upload(b"not an image", "ps")
    assert error.value.code is UserMessageCode.INVALID_UPLOAD


@pytest.mark.parametrize("language", ["ur", "ps"])
def test_analyze_upload_validates_mocked_model_response(monkeypatch, language: str) -> None:
    payload = analysis_payload(language)
    monkeypatch.setattr(service, "validate_upload", lambda *args: SimpleNamespace(
        image_bytes=b"image", media_type="image/png", language=language,
        request_id=payload["request_id"],
    ))
    runner_options = {}

    def fake_runner(**kwargs):
        runner_options.update(kwargs)
        return object()

    monkeypatch.setattr(service, "InMemoryRunner", fake_runner)

    class FinalEvent:
        content = SimpleNamespace(parts=[SimpleNamespace(text=json.dumps(payload))])

        @staticmethod
        def is_final_response():
            return True

    async def mocked_run(runner, content):
        assert len(content.parts) == 2
        assert f"language code {language}" in content.parts[0].text
        assert content.parts[1].inline_data.data == b"image"
        return [FinalEvent()]

    monkeypatch.setattr(service, "_run", mocked_run)
    previous_key = service.os.environ.get("GOOGLE_API_KEY")
    result = service.analyze_upload(b"bytes", language, Settings(google_api_key="test"))
    assert result.explanation_language == language
    assert result.details[0].medicine_name.value == "TEST-MED"
    assert runner_options["app_name"] == "nuskha_samjho"
    assert service.os.environ.get("GOOGLE_API_KEY") == previous_key


def test_provider_timeout_maps_to_safe_provider_error_and_restores_key(monkeypatch) -> None:
    payload = analysis_payload()
    monkeypatch.setattr(service, "validate_upload", lambda *args: SimpleNamespace(
        image_bytes=b"image", media_type="image/png", language="ur",
        request_id=payload["request_id"],
    ))
    monkeypatch.setattr(service, "InMemoryRunner", lambda **kwargs: object())

    async def failed_run(*args):
        raise TimeoutError("private image or credential detail")

    monkeypatch.setattr(service, "_run", failed_run)
    monkeypatch.setenv("GOOGLE_API_KEY", "existing-test-key")

    with pytest.raises(SafeApplicationError) as error:
        service.analyze_upload(b"bytes", "ur", Settings(google_api_key="request-test-key"))

    assert error.value.code is UserMessageCode.PROVIDER_UNAVAILABLE
    assert "private image" not in str(error.value)
    assert service.os.environ["GOOGLE_API_KEY"] == "existing-test-key"


def test_missing_evidence_downgrades_confirmed_field() -> None:
    payload = analysis_payload()
    payload["details"][0]["dosage"]["evidence"] = "not in source"
    from nuskha_samjho.domain.models import PrescriptionAnalysis

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))
    assert result.details[0].dosage.status == "unclear"
    assert result.details[0].dosage.value is None
    assert result.needs_professional_confirmation


def test_value_not_identical_to_evidence_is_downgraded_and_explanation_suppressed() -> None:
    payload = analysis_payload()
    payload["details"][0]["dosage"]["value"] = "DOSE-TEST-CHANGED"
    payload["explanation"] = "Synthetic explanation that may repeat the changed dose."
    from nuskha_samjho.domain.models import PrescriptionAnalysis

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.details[0].dosage.status == "unclear"
    assert result.details[0].dosage.value is None
    assert result.explanation is None
    assert result.needs_professional_confirmation


@pytest.mark.parametrize("language", ["ur", "ps"])
def test_unclear_field_suppresses_unverifiable_explanation(language: str) -> None:
    payload = analysis_payload(language)
    payload["details"][0]["dosage"] = {
        "status": "unclear",
        "source_text": "?",
        "evidence": "?",
        "value": None,
        "issue": "illegible",
    }
    payload["explanation"] = "May contain a medicine instruction not supported by fields."
    payload["needs_professional_confirmation"] = True
    payload["user_message_code"] = "partial_uncertainty"
    from nuskha_samjho.domain.models import PrescriptionAnalysis

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.explanation is None
    assert result.details[0].dosage.value is None
    assert result.needs_professional_confirmation


@pytest.mark.parametrize(
    ("image_status", "message_code"),
    [
        ("unreadable", "unreadable_image"),
        ("not_prescription", "not_prescription"),
        ("multiple_prescriptions", "multiple_prescriptions"),
    ],
)
def test_non_prescription_image_status_discards_extracted_content(
    image_status: str, message_code: str
) -> None:
    payload = analysis_payload()
    payload["image_status"] = image_status
    payload["explanation"] = "Untrusted explanation"
    from nuskha_samjho.domain.models import PrescriptionAnalysis

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.details == []
    assert result.explanation is None
    assert result.user_message_code.value == message_code
