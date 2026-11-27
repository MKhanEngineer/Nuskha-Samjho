"""Streamlit upload-to-analysis integration with a mocked model boundary."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from nuskha_samjho.application import service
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
