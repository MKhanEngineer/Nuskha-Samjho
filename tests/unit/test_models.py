"""Typed-model tests; skipped until declared dependencies are installed."""

import pytest

pytest.importorskip("pydantic")

from pydantic import ValidationError

from nuskha_samjho.domain.models import (
    ExtractedField,
    FieldStatus,
    HelpResult,
    PrescriptionAnalysis,
    PrescriptionDetail,
    PrescriptionRequest,
)
from tests.fixtures.prescriptions import analysis_payload


def test_analysis_payload_parses_into_typed_models() -> None:
    parsed = PrescriptionAnalysis.model_validate(analysis_payload("ps"))

    assert parsed.explanation_language == "ps"
    assert parsed.details[0].additional_instruction.status is FieldStatus.NOT_PRESENT


def test_english_analysis_payload_is_valid() -> None:
    parsed = PrescriptionAnalysis.model_validate(analysis_payload("en"))

    assert parsed.explanation_language == "en"


def test_help_result_supports_all_three_languages() -> None:
    for language in ("en", "ur", "ps"):
        result = HelpResult(
            language=language,
            document_type="Question",
            translation_or_answer="Answer",
            explanation="Explanation",
            unclear="None",
            disclaimer="Disclaimer",
            plain_text="Question\nAnswer\nExplanation\nNone\nDisclaimer",
        )
        assert result.language == language


def test_not_present_field_rejects_a_value() -> None:
    with pytest.raises(ValidationError):
        ExtractedField(
            status=FieldStatus.NOT_PRESENT,
            source_text=None,
            evidence=None,
            value="invented",
            issue=None,
        )


def test_unclear_field_cannot_expose_a_candidate_value() -> None:
    with pytest.raises(ValidationError):
        ExtractedField(
            status=FieldStatus.UNCLEAR,
            source_text="AMOX?",
            evidence="AMOX?",
            value="AMOXICILLIN",
            issue="ambiguous",
        )


def test_confirmation_is_always_true_even_when_provider_returns_false() -> None:
    payload = analysis_payload()
    payload["details"][0]["dosage"] = {
        "status": "unclear",
        "source_text": "?",
        "evidence": "?",
        "value": None,
        "issue": "illegible",
    }
    payload["needs_professional_confirmation"] = False

    result = PrescriptionAnalysis.model_validate(payload)
    assert result.needs_professional_confirmation is True


def test_request_repr_does_not_expose_uploaded_bytes() -> None:
    request = PrescriptionRequest(
        image_bytes=b"private-image-sentinel",
        media_type="image/png",
        language="ur",
    )

    assert "private-image-sentinel" not in repr(request)
