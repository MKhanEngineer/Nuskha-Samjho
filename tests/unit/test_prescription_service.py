import json
import re
from io import BytesIO

import pytest
from PIL import Image

from nuskha_samjho.application import service
from nuskha_samjho.config import Settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.domain.models import FieldStatus, PrescriptionAnalysis
from tests.fixtures.prescriptions import analysis_payload, extracted_field


def png(size=(400, 400)):
    out = BytesIO()
    image = Image.new("RGB", size, "white")
    for y in range(20, size[1] - 20, 24):
        for x in range(20, size[0] - 20, 24):
            color = (0, 0, 0) if (x // 24 + y // 24) % 2 == 0 else (255, 255, 255)
            for dx in range(12):
                for dy in range(12):
                    image.putpixel((x + dx, y + dy), color)
    image.save(out, "PNG")
    return out.getvalue()


class _Event:
    def __init__(self, text):
        self.content = type("Content", (), {"parts": [type("Part", (), {"text": text})()]})()

    def is_final_response(self):
        return True


def test_analyze_upload_sends_image_to_adk_and_validates_result(monkeypatch):
    payload = analysis_payload("en")
    captured = {}

    class FakeRunner:
        def __init__(self, *, agent, app_name):
            captured["agent"] = agent
            captured["app_name"] = app_name

    async def run_agent(_runner, content):
        captured["content"] = content
        payload["request_id"] = re.search(
            r"exactly ([0-9a-f]+);", content.parts[0].text
        ).group(1)
        return [_Event(json.dumps(payload))]

    monkeypatch.setattr(service, "InMemoryRunner", FakeRunner)
    monkeypatch.setattr(service, "_run_agent", run_agent)
    monkeypatch.setattr(service, "_agent_for_settings", lambda settings: "configured-agent")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    result = service.analyze_upload(png(), "en", Settings(google_api_key="test-key"))

    assert isinstance(result, PrescriptionAnalysis)
    assert result.explanation_language == "en"
    assert captured["agent"] == "configured-agent"
    assert captured["app_name"] == "nuskha_samjho"
    parts = captured["content"].parts
    assert len(parts) == 2
    assert parts[1].inline_data.mime_type == "image/png"
    assert parts[1].inline_data.data == png()
    assert "GOOGLE_API_KEY" not in __import__("os").environ
    assert result.needs_professional_confirmation


def test_missing_google_key_is_a_safe_error():
    with pytest.raises(SafeApplicationError) as error:
        service.analyze_upload(png(), "ur", Settings())
    assert error.value.code is UserMessageCode.PROVIDER_UNAVAILABLE


def test_invalid_model_json_is_a_safe_error(monkeypatch):
    class FakeRunner:
        def __init__(self, *, agent, app_name):
            pass

    async def run_agent(_runner, _content):
        return [_Event("not json")]

    monkeypatch.setattr(service, "InMemoryRunner", FakeRunner)
    monkeypatch.setattr(service, "_run_agent", run_agent)
    monkeypatch.setattr(service, "_agent_for_settings", lambda settings: object())
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(SafeApplicationError) as error:
        service.analyze_upload(png(), "ur", Settings(google_api_key="test-key"))
    assert error.value.code is UserMessageCode.MODEL_OUTPUT_INVALID


def test_model_timeout_is_a_safe_provider_failure(monkeypatch):
    class FakeRunner:
        def __init__(self, *, agent, app_name):
            pass

    async def slow_run(_runner, _content):
        import asyncio
        await asyncio.sleep(0.1)

    monkeypatch.setattr(service, "InMemoryRunner", FakeRunner)
    monkeypatch.setattr(service, "_run_agent", slow_run)
    monkeypatch.setattr(service, "_agent_for_settings", lambda settings: object())
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(SafeApplicationError) as error:
        service.analyze_upload(
            png(), "ur", Settings(google_api_key="test-key", gemini_timeout_seconds=0.001)
        )
    assert error.value.code is UserMessageCode.PROVIDER_UNAVAILABLE
    assert "GOOGLE_API_KEY" not in __import__("os").environ


def test_confirmed_field_without_matching_evidence_is_downgraded():
    payload = analysis_payload()
    payload["details"][0]["dosage"]["source_text"] = "unclear source"
    payload["needs_professional_confirmation"] = False
    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))
    assert result.details[0].dosage.value is None
    assert result.needs_professional_confirmation
    assert result.user_message_code is UserMessageCode.PARTIAL_UNCERTAINTY


def test_readable_prescription_always_requires_professional_confirmation():
    result = service._require_evidence(PrescriptionAnalysis.model_validate(analysis_payload()))

    assert result.needs_professional_confirmation
    assert result.user_message_code is UserMessageCode.SUCCESS


def test_non_latin_script_is_never_confirmed():
    payload = analysis_payload()
    gujarati = "ડોઝ"
    payload["details"][0]["dosage"] = extracted_field(
        "confirmed", source_text=gujarati, evidence=gujarati, value=gujarati
    )

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.details[0].dosage.status is FieldStatus.UNCLEAR
    assert result.details[0].dosage.value is None
    assert result.user_message_code is UserMessageCode.PARTIAL_UNCERTAINTY


def test_unsupported_script_in_source_evidence_cannot_confirm_transliteration():
    payload = analysis_payload()
    payload["details"][0]["dosage"] = extracted_field(
        "confirmed", source_text="dose ડોઝ", evidence="dose", value="dose"
    )

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.details[0].dosage.status is FieldStatus.UNCLEAR
    assert result.details[0].dosage.value is None


def test_dosage_is_not_copied_into_frequency():
    payload = analysis_payload()
    dose = payload["details"][0]["dosage"]
    payload["details"][0]["frequency"] = dict(dose)

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.details[0].frequency.status is FieldStatus.UNCLEAR
    assert result.details[0].frequency.value is None
    assert result.user_message_code is UserMessageCode.PARTIAL_UNCERTAINTY


def test_dosage_schedule_pattern_is_never_accepted_as_frequency():
    payload = analysis_payload()
    payload["details"][0]["frequency"] = extracted_field(
        "confirmed", source_text="1-1-1", evidence="1-1-1", value="1-1-1"
    )

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.details[0].frequency.status is FieldStatus.UNCLEAR
    assert result.details[0].frequency.value is None


@pytest.mark.parametrize("image_status", ["unreadable", "not_prescription", "multiple_prescriptions"])
def test_confirmation_remains_true_for_non_readable_or_non_prescription_results(image_status):
    payload = analysis_payload()
    payload["image_status"] = image_status
    payload["needs_professional_confirmation"] = False

    result = service._require_evidence(PrescriptionAnalysis.model_validate(payload))

    assert result.needs_professional_confirmation is True
