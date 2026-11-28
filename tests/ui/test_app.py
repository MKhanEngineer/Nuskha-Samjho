"""Streamlit upload-to-analysis integration with a mocked model boundary."""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from nuskha_samjho import config, tts
from nuskha_samjho.application import service
from nuskha_samjho.config import Settings
from nuskha_samjho.domain.models import PrescriptionAnalysis
from tests.fixtures.prescriptions import analysis_payload


ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("language", ["ur", "ps"])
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
    if language == "ps":
        app.selectbox[0].select("Pashto").run()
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
    app.file_uploader[0].set_value(
        ("synthetic_prescription.png", image, "image/png")
    ).run()
    app.button[0].click().run()
    app.button[1].click().run()

    assert not app.exception
    assert tts_calls and tts_calls[0][1] == "ur"
    assert "TEST-MED" in tts_calls[0][0]
    assert audio_calls == [(audio_bytes, {"format": "audio/mpeg"})]
