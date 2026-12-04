"""Streamlit upload-to-analysis integration with a mocked model boundary."""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from nuskha_samjho import config, tts
from nuskha_samjho.application import service
from nuskha_samjho.config import Settings
from nuskha_samjho.domain.models import HelpResult, PrescriptionAnalysis
from tests.fixtures.prescriptions import analysis_payload


ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("language", ["en", "ur", "ps"])
def test_streamlit_upload_reaches_analysis_and_renders_checked_result(
    monkeypatch, language: str
) -> None:
    image = (ROOT / "tests/fixtures/synthetic_prescription.png").read_bytes()
    calls = []

    def fake_analyze(data: bytes, requested_language: str, settings):
        calls.append((data, requested_language))
        return PrescriptionAnalysis.model_validate(analysis_payload(requested_language))

    monkeypatch.setattr(service, "analyze_upload", fake_analyze)
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.radio[0].set_value("Prescription image").run()
    labels = {"en": "English", "ur": "Urdu", "ps": "Pashto"}
    app.selectbox[0].select(labels[language]).run()
    app.file_uploader[0].set_value(
        ("synthetic_prescription.png", image, "image/png")
    ).run()

    app.button[0].click().run()

    assert not app.exception
    assert not app.error
    assert calls == [(image, language)]
    assert app.session_state["analysis"].explanation_language == language
    assert app.session_state["analysis"].details[0].medicine_name.value == "TEST-MED"


def test_explanation_remains_visible_when_elevenlabs_is_not_configured(monkeypatch) -> None:
    image = (ROOT / "tests/fixtures/synthetic_prescription.png").read_bytes()

    def fake_analyze(data: bytes, requested_language: str, settings):
        return PrescriptionAnalysis.model_validate(analysis_payload(requested_language))

    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.setattr(service, "analyze_upload", fake_analyze)
    monkeypatch.setattr(config, "load_settings", lambda **_kwargs: Settings())
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.radio[0].set_value("Prescription image").run()
    app.file_uploader[0].set_value(
        ("synthetic_prescription.png", image, "image/png")
    ).run()
    app.button[0].click().run()

    assert not app.exception
    assert any("TEST-MED" in item.value for item in app.get("markdown"))
    assert any(
        "Speech playback is unavailable because ElevenLabs is not configured."
        in item.value
        for item in app.caption
    )
    assert not any(
        "No explanation is available" in item.value for item in app.caption
    )


def test_generated_audio_is_passed_to_streamlit_audio_player(monkeypatch) -> None:
    image = (ROOT / "tests/fixtures/synthetic_prescription.png").read_bytes()
    audio_bytes = b"synthetic-mp3"
    audio_calls = []
    tts_calls = []

    def fake_analyze(data: bytes, requested_language: str, settings):
        return PrescriptionAnalysis.model_validate(analysis_payload(requested_language))

    monkeypatch.setattr(service, "analyze_upload", fake_analyze)
    monkeypatch.setattr(
        config,
        "load_settings",
        lambda **_kwargs: Settings(elevenlabs_api_key="test-key"),
    )

    def fake_synthesize(text, settings, language_code):
        tts_calls.append((text, language_code))
        return audio_bytes

    monkeypatch.setattr(tts, "synthesize_speech", fake_synthesize)
    monkeypatch.setattr(
        st, "audio", lambda data, **kwargs: audio_calls.append((data, kwargs))
    )

    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.radio[0].set_value("Prescription image").run()
    app.file_uploader[0].set_value(
        ("synthetic_prescription.png", image, "image/png")
    ).run()
    app.button[0].click().run()
    app.button[1].click().run()

    assert not app.exception
    assert tts_calls and tts_calls[0][1] == "en"
    assert "TEST-MED" in tts_calls[0][0]
    assert audio_calls == [(audio_bytes, {"format": "audio/mpeg"})]


@pytest.mark.parametrize("language", ["en", "ur", "ps"])
def test_chat_questions_use_existing_help_service_and_render_direction(
    monkeypatch, language: str
) -> None:
    calls = []
    help_result = HelpResult(
        language=language,
        document_type="Question",
        translation_or_answer="Readable answer",
        explanation="Simple explanation",
        unclear="None",
        disclaimer="Required disclaimer",
        plain_text="Readable answer",
    )

    def fake_text(text, requested_language, _settings):
        calls.append((text, requested_language))
        return help_result

    monkeypatch.setattr(service, "analyze_text", fake_text)
    monkeypatch.setattr(config, "load_settings", lambda **_kwargs: Settings())

    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.selectbox[0].select({"en": "English", "ur": "Urdu", "ps": "Pashto"}[language]).run()
    app.chat_input[0].set_value("Explain this").run()

    assert not app.exception
    assert calls == [("Explain this", language)]
    assert [message["role"] for message in app.session_state["chat_messages"]] == [
        "user",
        "assistant",
    ]
    rendered = [item.value for item in app.get("markdown")]
    expected_direction = "rtl" if language in {"ur", "ps"} else "ltr"
    assert any(f'dir="{expected_direction}"' in item and "Readable answer" in item for item in rendered)


def test_voice_transcript_can_be_reviewed_edited_and_sent(monkeypatch) -> None:
    calls = []
    result = HelpResult(
        language="en",
        document_type="Question",
        translation_or_answer="A reviewed answer.",
        explanation="Simple explanation",
        unclear="None",
        disclaimer="Required disclaimer",
        plain_text="A reviewed answer.",
    )

    def fake_text(text, language, _settings):
        calls.append((text, language))
        return result

    monkeypatch.setattr(service, "analyze_text", fake_text)
    monkeypatch.setattr(config, "load_settings", lambda **_kwargs: Settings())
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.session_state["voice_transcript"] = "raw transcript"
    app.run()
    app.text_area[0].set_value("edited question").run()
    app.button[0].click().run()

    assert not app.exception
    assert calls == [("edited question", "en")]
    assert [message["role"] for message in app.session_state["chat_messages"]] == [
        "user",
        "assistant",
    ]


def test_non_prescription_image_still_uses_help_flow(monkeypatch) -> None:
    image = (ROOT / "tests/fixtures/synthetic_prescription.png").read_bytes()
    calls = []
    help_result = HelpResult(
        language="en",
        document_type="Document",
        translation_or_answer="Readable answer",
        explanation="Simple explanation",
        unclear="None",
        disclaimer="Required disclaimer",
        plain_text="Topic: Document\nAnswer: Readable answer\nDisclaimer: Required disclaimer",
    )

    def fake_text(text, language, _settings):
        calls.append(("text", text, language))
        return help_result

    def fake_image(data, language, _settings):
        calls.append(("image", data, language))
        return help_result

    monkeypatch.setattr(service, "analyze_text", fake_text)
    monkeypatch.setattr(service, "analyze_document_upload", fake_image)
    monkeypatch.setattr(config, "load_settings", lambda **_kwargs: Settings())

    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.radio[0].set_value("Text or other document").run()
    app.file_uploader[0].set_value(
        ("document.png", image, "image/png")
    ).run()
    app.button[0].click().run()
    assert not app.exception
    assert calls == [("image", image, "en")]


def test_uncertain_image_selection_routes_to_strict_prescription_flow(monkeypatch) -> None:
    image = (ROOT / "tests/fixtures/synthetic_prescription.png").read_bytes()
    calls = []

    def fake_analyze(data, language, _settings):
        calls.append((data, language))
        return PrescriptionAnalysis.model_validate(analysis_payload(language))

    monkeypatch.setattr(service, "analyze_upload", fake_analyze)
    monkeypatch.setattr(config, "load_settings", lambda **_kwargs: Settings())
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.radio[0].set_value("Not sure if the image is a prescription").run()
    app.file_uploader[0].set_value(("maybe.png", image, "image/png")).run()
    app.button[0].click().run()

    assert not app.exception
    assert calls == [(image, "en")]
    assert any("strict prescription checks" in item.value for item in app.warning)


def test_chat_tts_speaks_validated_answer_with_disclaimer(monkeypatch) -> None:
    spoken = []
    audio_bytes = b"validated-answer-audio"
    result = HelpResult(
        language="en",
        document_type="Question",
        translation_or_answer="A deductible is paid first.",
        explanation="It is the amount you cover before insurance helps.",
        unclear="None",
        disclaimer="Required disclaimer",
        plain_text="Topic: Question\nAnswer: A deductible is paid first.\nDisclaimer: Required disclaimer",
    )
    monkeypatch.setattr(service, "analyze_text", lambda *_args: result)
    monkeypatch.setattr(
        config,
        "load_settings",
        lambda **_kwargs: Settings(elevenlabs_api_key="test-key"),
    )
    monkeypatch.setattr(
        tts,
        "synthesize_speech",
        lambda text, _settings, language_code: spoken.append((text, language_code)) or audio_bytes,
    )
    monkeypatch.setattr(st, "audio", lambda *_args, **_kwargs: None)

    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.chat_input[0].set_value("What is a deductible?").run()
    app.button[0].click().run()

    assert not app.exception
    assert spoken == [(result.plain_text, "en")]
    assert "Required disclaimer" in spoken[0][0]
    assert not spoken[0][0].lstrip().startswith("{")
