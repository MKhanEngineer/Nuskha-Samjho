"""Streamlit interface for the Phase 1 prescription reader."""

from __future__ import annotations

from hashlib import sha256

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from nuskha_samjho.config import load_settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode, safe_message
from nuskha_samjho.domain.models import FieldStatus
from nuskha_samjho.application.service import analyze_upload
from nuskha_samjho.tts import synthesize_speech


def _streamlit_secrets():
    """Return configured Streamlit secrets, or an empty map when absent."""
    try:
        return dict(st.secrets)
    except StreamlitSecretNotFoundError:
        return {}


st.set_page_config(page_title="Nuskha Samjho", page_icon="💊")
st.title("Nuskha Samjho")
st.write("Upload one prescription image to read its visible instructions.")
st.info("This tool can make mistakes. Confirm medicine names and instructions with a pharmacist or doctor.")
st.caption("Gemini analyzes the uploaded image. Handwriting and unclear fields may not be readable; confirm all instructions with a pharmacist or doctor.")

language_label = st.selectbox("Explanation language", ["Urdu", "Pashto"])
language = "ur" if language_label == "Urdu" else "ps"
if st.session_state.get("analysis_language") not in {None, language}:
    st.session_state.pop("analysis", None)
    st.session_state.pop("settings", None)
    st.session_state.pop("audio", None)
st.session_state["analysis_language"] = language
upload = st.file_uploader("Prescription image", type=["jpg", "jpeg", "png", "webp"])

if upload is not None:
    upload_digest = sha256(upload.getvalue()).hexdigest()
    if st.session_state.get("upload_digest") != upload_digest:
        st.session_state.pop("analysis", None)
        st.session_state.pop("settings", None)
        st.session_state.pop("audio", None)
        st.session_state["upload_digest"] = upload_digest
    if st.button("Read prescription", type="primary"):
        image_bytes = upload.getvalue()
        try:
            settings = load_settings(secrets=_streamlit_secrets())
            with st.spinner("Reading the image…"):
                result = analyze_upload(image_bytes, language, settings)
            st.session_state["analysis"] = result
            st.session_state["settings"] = settings
        except SafeApplicationError as exc:
            st.error(safe_message(exc.code))
        except Exception:
            st.error(safe_message(UserMessageCode.PROCESSING_FAILED))
        finally:
            image_bytes = None
else:
    st.session_state.pop("analysis", None)
    st.session_state.pop("settings", None)
    st.session_state.pop("audio", None)
    st.session_state.pop("upload_digest", None)

result = st.session_state.get("analysis")
if result is not None:
    if result.user_message_code is UserMessageCode.PARTIAL_UNCERTAINTY:
        st.warning(safe_message(result.user_message_code))
    elif result.user_message_code is not UserMessageCode.SUCCESS:
        st.error(safe_message(result.user_message_code))
    st.subheader("Extracted details")
    if not result.details and result.image_status.value in {"readable", "partially_readable"}:
        st.warning("No medicine details could be safely extracted.")
    for index, detail in enumerate(result.details, start=1):
        st.markdown(f"**Prescription line {index}**")
        if detail.medicine_name.source_text:
            st.write(f"Visible source text: {detail.medicine_name.source_text}")
        for label, field in (
            ("Medicine name", detail.medicine_name),
            ("Dosage", detail.dosage),
            ("Frequency", detail.frequency),
            ("Timing", detail.timing),
            ("Additional instruction", detail.additional_instruction),
        ):
            if field.status is FieldStatus.CONFIRMED:
                st.write(f"{label}: {field.value}")
            elif field.status is FieldStatus.UNCLEAR:
                st.warning(f"{label}: unclear; please confirm with a pharmacist or doctor.")
            else:
                st.write(f"{label}: not stated")
    if result.explanation:
        st.subheader("Explanation")
        st.write(result.explanation)

        # --- Audio playback via ElevenLabs TTS ---
        settings = st.session_state.get("settings")
        if settings and settings.elevenlabs_api_key:
            if st.button("🔊 Listen to explanation", key="tts_button"):
                try:
                    with st.spinner("Generating audio…"):
                        audio_bytes = synthesize_speech(
                            result.explanation,
                            settings,
                            language_code=result.explanation_language,
                        )
                    st.session_state["audio"] = audio_bytes
                except SafeApplicationError as exc:
                    st.warning(safe_message(exc.code))
                except Exception:
                    st.warning(safe_message(UserMessageCode.TTS_FAILED))
            if st.session_state.get("audio"):
                st.audio(st.session_state["audio"], format="audio/mpeg")
        else:
            st.caption("Speech playback is unavailable because ElevenLabs is not configured.")

    if result.needs_professional_confirmation:
        st.warning("Some information is unclear. Do not rely on it until a pharmacist or doctor confirms it.")
