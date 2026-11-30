"""Shared plain-text presentation for prescription and general results."""

from __future__ import annotations

from nuskha_samjho.domain.errors import UserMessageCode, safe_message
from nuskha_samjho.domain.models import FieldStatus, HelpResult, Language, PrescriptionAnalysis

PRESCRIPTION_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "medicine": "Medicine",
        "how_much": "Dose/schedule",
        "how_often": "How often",
        "when": "Timing with food",
        "other": "Duration/other instructions",
        "not_clear": "not clear",
        "confirm": "Please confirm with a doctor or pharmacist.",
        "not_stated": "not written",
        "as_written": "as written",
        "upload_prompt": "Please upload a clear photo of the prescription.",
        "retake_prompt": "Please take a clearer, sharper photo of the prescription.",
        "not_prescription": "This image does not appear to show a prescription.",
    },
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


def display_message(result: PrescriptionAnalysis) -> str | None:
    labels = PRESCRIPTION_LABELS[result.explanation_language]
    if result.user_message_code is UserMessageCode.NOT_PRESCRIPTION:
        return labels["not_prescription"]
    if result.user_message_code is UserMessageCode.UNREADABLE_IMAGE:
        return labels["retake_prompt"]
    if result.user_message_code is UserMessageCode.SUCCESS:
        return None
    return safe_message(result.user_message_code)


def speech_text(result: HelpResult | PrescriptionAnalysis) -> str | None:
    if isinstance(result, HelpResult):
        # HelpResult is created only after the provider response has been parsed
        # into the final human-readable five-section presentation.
        return result.plain_text
    labels = PRESCRIPTION_LABELS[result.explanation_language]
    lines: list[str] = []
    for detail in result.details:
        for label, field in (
            (labels["medicine"], detail.medicine_name),
            (labels["how_much"], detail.dosage),
            (labels["how_often"], detail.frequency),
            (labels["when"], detail.timing),
            (labels["other"], detail.additional_instruction),
        ):
            if field.status is FieldStatus.CONFIRMED and field.value:
                lines.append(f"{label}: {field.value}")
    return "\n".join(lines).strip() or None


def render_help(result: HelpResult) -> str:
    return result.plain_text
