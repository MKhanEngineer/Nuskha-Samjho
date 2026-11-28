"""Streamlit interface for the Phase 1 prescription reader."""

from __future__ import annotations

import html
from hashlib import sha256

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from nuskha_samjho.config import load_settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode, safe_message
from nuskha_samjho.domain.models import FieldStatus
from nuskha_samjho.application.service import analyze_upload
from nuskha_samjho.tts import synthesize_speech

_LABELS = {
    "ur": {
        "medicine": "دوا کا نام",
        "how_much": "خوراک/شیڈول",
        "how_often": "کتنی بار",
        "when": "کھانے کے حوالے سے وقت",
        "other": "مدت/دیگر ہدایات",
        "not_clear": "واضح نہیں",
        "confirm": "براہ کرم ڈاکٹر یا فارماسسٹ سے تصدیق کریں۔",
        "not_stated": "لکھا نہیں",
        "as_written": "جیسا لکھا ہے",
        "upload_prompt": "براہ کرم نسخے کی واضح تصویر اپ لوڈ کریں۔",
        "retake_prompt": "براہ کرم نسخے کی واضح اور تیز تصویر دوبارہ لیں۔",
        "not_prescription": "یہ نسخے کی تصویر معلوم نہیں ہوتی۔ براہ کرم نسخے کی تصویر اپ لوڈ کریں۔",
    },
    "ps": {
        "medicine": "د درمل نوم",
        "how_much": "خوراک/مهالویش",
        "how_often": "څو ځله",
        "when": "د خوړو سره وخت",
        "other": "موده/نورې لارښوونې",
        "not_clear": "روښانه نه ده",
        "confirm": "مهرباني وکړئ ډاکټر یا فارماسسټ سره یې تایید کړئ۔",
        "not_stated": "نه دی لیکل شوی",
        "as_written": "لکه چې لیکل شوی",
        "upload_prompt": "مهرباني وکړئ د نسخې روښانه انځور پورته کړئ۔",
        "retake_prompt": "مهرباني وکړئ د نسخې روښانه او تیزه انځور بیا واخلئ۔",
        "not_prescription": "دا د نسخې انځور نه ښکاري۔ مهرباني وکړئ د نسخې انځور پورته کړئ۔",
    },
}


def _summary_text(result) -> str | None:
    labels = _LABELS.get(result.explanation_language, _LABELS["ur"])
    lines: list[str] = []
    for detail in result.details:
        confirmed: list[str] = []
        for label, field in (
            (labels["medicine"], detail.medicine_name),
            (labels["how_much"], detail.dosage),
            (labels["how_often"], detail.frequency),
            (labels["when"], detail.timing),
            (labels["other"], detail.additional_instruction),
        ):
            if field.status is FieldStatus.CONFIRMED and field.value:
                confirmed.append(f"{label}: {field.value}")
        if confirmed:
            lines.extend(confirmed)
            lines.append("")
    if not lines:
        return None
    lines.append(labels["confirm"])
    return "\n".join(lines).strip()


def _plain_text(result) -> str:
    labels = _LABELS.get(result.explanation_language, _LABELS["ur"])
    lines: list[str] = []
    for detail in result.details:
        for label, field in (
            (labels["medicine"], detail.medicine_name),
            (labels["how_much"], detail.dosage),
            (labels["how_often"], detail.frequency),
            (labels["when"], detail.timing),
            (labels["other"], detail.additional_instruction),
        ):
            if field.status is FieldStatus.CONFIRMED:
                lines.append(f"{label}: {field.value}")
                if field.source_text:
                    lines.append(f"{labels['as_written']}: {field.source_text}")
            elif field.status is FieldStatus.UNCLEAR:
                lines.append(f"{label}: {labels['not_clear']}")
            else:
                lines.append(f"{label}: {labels['not_stated']}")
        lines.append("")
    lines.append(labels["confirm"])
    return "\n".join(lines).strip()


def _display_message(result) -> str | None:
    labels = _LABELS.get(result.explanation_language, _LABELS["ur"])
    if result.user_message_code is UserMessageCode.NOT_PRESCRIPTION:
        return labels["not_prescription"]
    if result.user_message_code is UserMessageCode.UNREADABLE_IMAGE:
        return labels["retake_prompt"]
    if result.user_message_code is UserMessageCode.SUCCESS:
        return None
    return safe_message(result.user_message_code)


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
if upload is None:
    st.info(_LABELS[language]["upload_prompt"])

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
    message = _display_message(result)
    if result.user_message_code is UserMessageCode.PARTIAL_UNCERTAINTY:
        if message:
            st.warning(message)
    elif message:
        st.error(message)
    if result.details or result.image_status.value in {
        "readable",
        "partially_readable",
    }:
        st.subheader("Prescription details")
        plain = html.escape(_plain_text(result)).replace("\n", "<br>")
        st.markdown(
            f'<div dir="rtl" style="white-space:normal">{plain}</div>',
            unsafe_allow_html=True,
        )
        settings = st.session_state.get("settings")
        summary = _summary_text(result)
        if settings and settings.elevenlabs_api_key and summary:
            if st.button("🔊 Listen to explanation", key="tts_button"):
                try:
                    with st.spinner("Generating audio…"):
                        audio_bytes = synthesize_speech(
                            summary,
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
        elif not (settings and settings.elevenlabs_api_key):
            st.caption("Speech playback is unavailable because ElevenLabs is not configured.")
    if result.needs_professional_confirmation and result.user_message_code is UserMessageCode.SUCCESS:
        st.warning(_LABELS.get(result.explanation_language, _LABELS["ur"])["confirm"])
