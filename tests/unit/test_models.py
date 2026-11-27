"""Typed-model tests; skipped until declared dependencies are installed."""

import pytest

pytest.importorskip("pydantic")

from pydantic import ValidationError

from nuskha_samjho.domain.models import (
    ExtractedField,
    FieldStatus,
    PrescriptionAnalysis,
    PrescriptionDetail,
    PrescriptionRequest,
)
from tests.fixtures.prescriptions import analysis_payload


def test_analysis_payload_parses_into_typed_models() -> None:
    parsed = PrescriptionAnalysis.model_validate(analysis_payload("ps"))

    assert parsed.explanation_language == "ps"
    assert parsed.details[0].additional_instruction.status is FieldStatus.NOT_PRESENT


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


def test_unclear_field_requires_professional_confirmation() -> None:
    payload = analysis_payload()
    payload["details"][0]["dosage"] = {
        "status": "unclear",
        "source_text": "?",
        "evidence": "?",
        "value": None,
        "issue": "illegible",
    }
    payload["needs_professional_confirmation"] = False

    with pytest.raises(ValidationError):
        PrescriptionAnalysis.model_validate(payload)


def test_request_repr_does_not_expose_uploaded_bytes() -> None:
    request = PrescriptionRequest(
        image_bytes=b"private-image-sentinel",
        media_type="image/png",
        language="ur",
    )

    assert "private-image-sentinel" not in repr(request)


def test_gemini_response_schema_omits_unsupported_additional_properties() -> None:
    from google.genai import _transformers

    schema = _transformers.t_schema(None, PrescriptionAnalysis)
    schema_dict = schema.model_dump(
        exclude_unset=True, exclude_none=True, by_alias=True
    )

    def find_additional_properties(value):
        if isinstance(value, dict):
            if {"additionalProperties", "additional_properties"} & value.keys():
                return True
            return any(find_additional_properties(child) for child in value.values())
        if isinstance(value, list):
            return any(find_additional_properties(child) for child in value)
        return False

    assert not find_additional_properties(schema_dict)
    assert set(schema_dict["properties"]) >= {
        "request_id",
        "image_status",
        "details",
        "explanation_language",
        "explanation",
        "needs_professional_confirmation",
        "user_message_code",
    }
