"""Streamlit interface for the Phase 1 prescription reader."""

from __future__ import annotations

import html
from hashlib import sha256

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from nuskha_samjho.application.service import analyze_document_upload, analyze_text, analyze_upload
from nuskha_samjho.config import load_settings
from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode, safe_message
from nuskha_samjho.domain.models import FieldStatus, HelpResult
from nuskha_samjho.presentation import PRESCRIPTION_LABELS as _LABELS
from nuskha_samjho.presentation import display_message as _display_message
from nuskha_samjho.presentation import speech_text
from nuskha_samjho.stt import transcribe_speech
from nuskha_samjho.tts import synthesize_speech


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


def _streamlit_secrets():
    """Return configured Streamlit secrets, or an empty map when absent."""
    try:
        return dict(st.secrets)
    except StreamlitSecretNotFoundError:
        return {}


def _render_chat_text(text: str, language: str) -> None:
    """Render chat text with the selected script direction, escaping HTML."""
    direction = "rtl" if language in {"ur", "ps"} else "ltr"
    safe_text = html.escape(text).replace("\n", "<br>")
    st.markdown(
        f'<div dir="{direction}" lang="{language}" style="white-space:normal">'
        f"{safe_text}</div>",
        unsafe_allow_html=True,
    )


st.set_page_config(page_title="Nuskha Samjho", page_icon="💊")
st.title("Nuskha Samjho")
st.write("Ask a question, explain a document, or read a prescription carefully.")
st.info("Medical explanations are general information. Confirm medicine names and instructions with a pharmacist or doctor.")

language_label = st.selectbox("Explanation language", ["English", "Urdu", "Pashto"])
language = {"English": "en", "Urdu": "ur", "Pashto": "ps"}[language_label]
if st.session_state.get("analysis_language") not in {None, language}:
    st.session_state.pop("analysis", None)
    st.session_state.pop("settings", None)
    st.session_state.pop("audio", None)
    st.session_state.pop("chat_messages", None)
st.session_state["analysis_language"] = language
input_mode = st.radio(
    "What would you like help with?",
    ["Text or other document", "Prescription image", "Not sure if the image is a prescription"],
    key="input_mode",
)
if st.session_state.get("last_input_mode") not in {None, input_mode}:
    for key in ("analysis", "settings", "audio", "upload_digest"):
        st.session_state.pop(key, None)
st.session_state["last_input_mode"] = input_mode

is_general = input_mode == "Text or other document"
is_unsure = input_mode == "Not sure if the image is a prescription"
if is_general:
    st.session_state.setdefault("chat_messages", [])
    for index, message in enumerate(st.session_state["chat_messages"]):
        with st.chat_message(message["role"]):
            _render_chat_text(message["content"], message.get("language", language))
            if message["role"] == "assistant" and message.get("settings"):
                settings_for_message = message["settings"]
                spoken = speech_text(message["result"])
                if settings_for_message.elevenlabs_api_key and spoken:
                    if st.button("Listen to answer", key=f"chat_tts_{index}"):
                        try:
                            with st.spinner("Generating audio…"):
                                message["audio"] = synthesize_speech(
                                    spoken,
                                    settings_for_message,
                                    language_code=message["result"].language,
                                )
                        except SafeApplicationError as exc:
                            st.warning(safe_message(exc.code))
                        except Exception:
                            st.warning(safe_message(UserMessageCode.TTS_FAILED))
                    if message.get("audio"):
                        st.audio(message["audio"], format="audio/mpeg")
                elif not settings_for_message.elevenlabs_api_key:
                    st.caption("Speech playback is unavailable because ElevenLabs is not configured.")
    prompt = None
    if st.session_state.get("voice_transcript") is not None:
        revision = st.session_state.get("voice_transcript_revision", 0)
        transcript = st.text_area(
            "Review and edit the voice transcript",
            value=st.session_state["voice_transcript"],
            max_chars=4000,
            key=f"voice_transcript_editor_{revision}",
        )
        send_transcript, discard_transcript = st.columns(2)
        if send_transcript.button("Send transcript", type="primary"):
            prompt = transcript.strip()
            st.session_state.pop("voice_transcript", None)
            st.session_state["voice_transcript_revision"] = revision + 1
            if not prompt:
                st.warning("Enter or record a question before sending it.")
                prompt = None
        if discard_transcript.button("Discard transcript"):
            st.session_state.pop("voice_transcript", None)
            st.session_state["voice_transcript_revision"] = revision + 1

    chat_submission = st.chat_input(
        "Ask a question or record one",
        max_chars=4000,
        key="chat_input",
        accept_audio=True,
    )
    if chat_submission:
        recorded_audio = getattr(chat_submission, "audio", None)
        if recorded_audio is not None:
            try:
                settings = load_settings(secrets=_streamlit_secrets())
                with st.spinner("Transcribing your recording…"):
                    transcript = transcribe_speech(
                        recorded_audio.getvalue(), settings, language_code=language
                    )
                revision = st.session_state.get("voice_transcript_revision", 0) + 1
                st.session_state["voice_transcript_revision"] = revision
                st.session_state["voice_transcript"] = transcript
                st.rerun()
            except SafeApplicationError as exc:
                st.error(safe_message(exc.code))
            except Exception:
                st.error(safe_message(UserMessageCode.STT_FAILED))
        else:
            prompt = getattr(chat_submission, "text", chat_submission)
    upload = st.file_uploader("Optional document image", type=["jpg", "jpeg", "png", "webp"])
    if upload is not None:
        st.caption("Choose Prescription image if the document may be a prescription.")
        if st.button("Get help with document", type="primary"):
            st.session_state.pop("analysis", None)
            st.session_state.pop("settings", None)
            st.session_state.pop("audio", None)
            try:
                settings = load_settings(secrets=_streamlit_secrets())
                with st.spinner("Reading the document…"):
                    result = analyze_document_upload(upload.getvalue(), language, settings)
                st.session_state["analysis"] = result
                st.session_state["settings"] = settings
            except SafeApplicationError as exc:
                st.error(safe_message(exc.code))
            except Exception:
                st.error(safe_message(UserMessageCode.CONTENT_UNAVAILABLE))
    if prompt:
        st.session_state["chat_messages"].append(
            {"role": "user", "content": prompt, "language": language}
        )
        try:
            settings = load_settings(secrets=_streamlit_secrets())
            with st.chat_message("assistant"):
                with st.spinner("Preparing an answer…"):
                    result = analyze_text(prompt, language, settings)
                _render_chat_text(result.plain_text, language)
                st.session_state["chat_messages"].append(
                    {
                        "role": "assistant",
                        "content": result.plain_text,
                        "language": language,
                        "result": result,
                        "settings": settings,
                    }
                )
        except SafeApplicationError as exc:
            error_message = safe_message(exc.code)
            st.session_state["chat_messages"].append(
                {"role": "assistant", "content": error_message, "language": language}
            )
            st.error(error_message)
        except Exception:
            error_message = safe_message(UserMessageCode.CONTENT_UNAVAILABLE)
            st.session_state["chat_messages"].append(
                {"role": "assistant", "content": error_message, "language": language}
            )
            st.error(error_message)
        st.rerun()
    text_input = ""
else:
    text_input = ""
    upload = st.file_uploader("Prescription image", type=["jpg", "jpeg", "png", "webp"])
    if is_unsure:
        st.warning("Uncertain images use strict prescription checks. They will not be treated as ordinary documents automatically.")
    elif upload is None:
        st.info(_LABELS[language]["upload_prompt"])

if upload is not None:
    upload_digest = sha256(input_mode.encode() + upload.getvalue()).hexdigest()
    if st.session_state.get("upload_digest") != upload_digest:
        st.session_state.pop("analysis", None)
        st.session_state.pop("settings", None)
        st.session_state.pop("audio", None)
        st.session_state["upload_digest"] = upload_digest
    submit_label = "Get help" if is_general else "Read prescription"
    if st.button(submit_label, type="primary"):
        st.session_state.pop("analysis", None)
        st.session_state.pop("settings", None)
        st.session_state.pop("audio", None)
        image_bytes = upload.getvalue()
        try:
            settings = load_settings(secrets=_streamlit_secrets())
            with st.spinner("Reading the image…"):
                if is_general or is_unsure:
                    result = analyze_document_upload(image_bytes, language, settings)
                else:
                    result = analyze_upload(image_bytes, language, settings)
            st.session_state["analysis"] = result
            st.session_state["settings"] = settings
        except SafeApplicationError as exc:
            st.error(safe_message(exc.code))
        except Exception:
            st.error(safe_message(UserMessageCode.PROCESSING_FAILED))
        finally:
            image_bytes = None
elif is_general:
    st.session_state.pop("upload_digest", None)
else:
    st.session_state.pop("analysis", None)
    st.session_state.pop("settings", None)
    st.session_state.pop("audio", None)
    st.session_state.pop("upload_digest", None)

result = st.session_state.get("analysis")
if result is not None:
    settings = st.session_state.get("settings")
    if isinstance(result, HelpResult):
        st.text(result.plain_text)
        spoken = speech_text(result)
        if settings and settings.elevenlabs_api_key and spoken:
            if st.button("Listen to answer", key="tts_button"):
                try:
                    with st.spinner("Generating audio…"):
                        st.session_state["audio"] = synthesize_speech(
                            spoken, settings, language_code=result.language
                        )
                except SafeApplicationError as exc:
                    st.warning(safe_message(exc.code))
                except Exception:
                    st.warning(safe_message(UserMessageCode.TTS_FAILED))
            if st.session_state.get("audio"):
                st.audio(st.session_state["audio"], format="audio/mpeg")
        elif not (settings and settings.elevenlabs_api_key):
            st.caption("Speech playback is unavailable because ElevenLabs is not configured.")
    else:
        message = _display_message(result)
        if result.user_message_code is UserMessageCode.PARTIAL_UNCERTAINTY:
            if message:
                st.warning(message)
        elif message:
            st.error(message)
    if not isinstance(result, HelpResult) and (result.details or result.image_status.value in {
        "readable",
        "partially_readable",
    }):
        st.subheader("Prescription details")
        plain = html.escape(_plain_text(result)).replace("\n", "<br>")
        st.markdown(
            f'<div dir="rtl" style="white-space:normal">{plain}</div>',
            unsafe_allow_html=True,
        )
        spoken = speech_text(result)
        if settings and settings.elevenlabs_api_key and spoken:
            if st.button("🔊 Listen to explanation", key="tts_button"):
                try:
                    with st.spinner("Generating audio…"):
                        audio_bytes = synthesize_speech(
                            spoken,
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
    if (
        not isinstance(result, HelpResult)
        and result.needs_professional_confirmation
        and result.user_message_code is UserMessageCode.SUCCESS
    ):
        st.warning(_LABELS.get(result.explanation_language, _LABELS["ur"])["confirm"])
