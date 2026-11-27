"""Small synthetic response fixtures with no patient or prescription data."""

from __future__ import annotations

from typing import Any


def extracted_field(
    status: str,
    *,
    source_text: str | None = None,
    evidence: str | None = None,
    value: str | None = None,
    issue: str | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "source_text": source_text,
        "evidence": evidence,
        "value": value,
        "issue": issue,
    }


def analysis_payload(language: str = "ur") -> dict[str, Any]:
    """Return a schema-valid synthetic analysis for tests."""

    confirmed_name = extracted_field(
        "confirmed", source_text="TEST-MED", evidence="TEST-MED", value="TEST-MED"
    )
    confirmed_dose = extracted_field(
        "confirmed", source_text="DOSE-TEST", evidence="DOSE-TEST", value="DOSE-TEST"
    )
    confirmed_timing = extracted_field(
        "confirmed", source_text="TIME-TEST", evidence="TIME-TEST", value="TIME-TEST"
    )
    not_present_frequency = extracted_field("not_present")
    not_present = extracted_field("not_present")
    return {
        "request_id": "opaque-test-request-001",
        "image_status": "readable",
        "details": [
            {
                "medicine_name": confirmed_name,
                "dosage": confirmed_dose,
                "frequency": not_present_frequency,
                "timing": confirmed_timing,
                "additional_instruction": not_present,
            }
        ],
        "explanation_language": language,
        "explanation": "Synthetic test explanation.",
        "needs_professional_confirmation": False,
        "user_message_code": "success",
    }
