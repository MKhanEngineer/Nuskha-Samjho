"""Contract checks for the internal Gemini/application result shape."""

from copy import deepcopy
import json
from pathlib import Path

from jsonschema import Draft202012Validator
import pytest

from tests.fixtures.prescriptions import analysis_payload


SCHEMA_PATH = (
    Path(__file__).parents[2]
    / "specs"
    / "001-prescription-explainer"
    / "contracts"
    / "prescription-result.schema.json"
)
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def test_schema_itself_is_valid() -> None:
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("language", ["ur", "ps"])
def test_valid_analysis_payload_matches_contract(language: str) -> None:
    VALIDATOR.validate(analysis_payload(language))


def test_contract_rejects_missing_required_detail_field() -> None:
    payload = analysis_payload()
    del payload["details"][0]["additional_instruction"]

    assert list(VALIDATOR.iter_errors(payload))


def test_contract_rejects_missing_request_id() -> None:
    payload = analysis_payload()
    del payload["request_id"]

    assert list(VALIDATOR.iter_errors(payload))


def test_contract_rejects_a_guessed_value_marked_not_present() -> None:
    payload = analysis_payload()
    payload["details"][0]["additional_instruction"]["value"] = "guessed value"

    assert list(VALIDATOR.iter_errors(payload))


def test_contract_rejects_confirmed_field_without_evidence() -> None:
    payload = analysis_payload()
    payload["details"][0]["dosage"]["evidence"] = None

    assert list(VALIDATOR.iter_errors(payload))


def test_contract_rejects_candidate_value_on_unclear_field() -> None:
    payload = analysis_payload()
    payload["details"][0]["dosage"] = {
        "status": "unclear",
        "source_text": "?",
        "evidence": "?",
        "value": "guessed dose",
        "issue": "ambiguous",
    }
    payload["needs_professional_confirmation"] = True
    payload["user_message_code"] = "partial_uncertainty"

    assert list(VALIDATOR.iter_errors(payload))


def test_contract_rejects_extra_fields() -> None:
    payload = deepcopy(analysis_payload())
    payload["unexpected"] = "not allowed"

    assert list(VALIDATOR.iter_errors(payload))
