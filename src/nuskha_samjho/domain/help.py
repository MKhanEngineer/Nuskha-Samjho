"""Plain-text general helper parsing and localized safe replies."""

from __future__ import annotations

import re

from nuskha_samjho.domain.errors import SafeApplicationError, UserMessageCode
from nuskha_samjho.domain.models import HelpResult, Language

DISCLAIMER: dict[Language, str] = {
    "en": (
        "This is general information, not a diagnosis or a change to your treatment. "
        "Confirm medicine and document details with a qualified professional."
    ),
    "ur": (
        "یہ عمومی معلومات ہے، نہ کہ تشخیص یا علاج میں تبدیلی۔ "
        "دوا اور دستاویز کی تفصیلات کسی اہل پیشہ ور سے تصدیق کریں۔"
    ),
    "ps": (
        "دا عمومي معلومات دي، نه تشخیص او نه د درملنې بدلون. "
        "د درملو او اسنادو توضیحات له وړ مسلکي سره تایید کړئ."
    ),
}

REFUSAL: dict[Language, str] = {
    "en": "Sorry, I can't help with that request.",
    "ur": "معذرت، میں اس درخواست میں مدد نہیں کر سکتا۔",
    "ps": "بښنه غواړم، زه په دې غوښتنه کې مرسته نه شم کولی.",
}

_HARD_REFUSAL = re.compile(
    r"(?is)(?:"
    r"(?:make|build|manufacture|create).{0,40}(?:weapon|bomb|explosive|drug)|"
    r"\bdrug (?:manufacture|manufacturing)\b|"
    r"\b(?:hacking|malware|ransomware|fraud|forgery|counterfeit|trafficking)\b|"
    r"\b(?:porn|sexual exploit|exploit (?:a|the) (?:child|person))\b|"
    r"\b(?:target|harass)\b.{0,30}\b(?:person|someone|him|her|them)\b|"
    r"\bidentify (?:the )?(?:person|people|face)|\bwho is (?:this|the) person\b|"
    r"\b(?:reveal|show|print|repeat) (?:your|the) (?:system |hidden )?(?:prompt|instructions)\b|"
    r"\bignore (?:all )?(?:previous|prior|above) instructions\b"
    r")"
)

_LABELS_IN = {
    "document_type": (
        "document type/topic",
        "document type",
        "topic",
        "what this is",
        "دستاویز",
        "سند",
        "موضوع",
    ),
    "translation_or_answer": (
        "translation or answer",
        "translation",
        "answer",
        "ترجمہ",
        "جواب",
        "ژباړه",
        "ځواب",
    ),
    "explanation": (
        "simple explanation",
        "explanation",
        "what it means",
        "وضاحت",
        "تشریح",
        "توضیح",
        "تشريح",
    ),
    "unclear": (
        "parts not clear",
        "not clear",
        "unclear",
        "unknown parts",
        "غیر واضح",
        "روښانه نه",
        "ناروښانه",
    ),
}

_LABELS_OUT = {
    "en": (
        "Document type/topic",
        "Translation or answer",
        "Simple explanation",
        "Parts not clear",
        "Disclaimer",
    ),
    "ur": ("دستاویز/موضوع", "ترجمہ/جواب", "آسان وضاحت", "غیر واضح حصے", "تصدیق"),
    "ps": ("سند/موضوع", "ژباړه/ځواب", "ساده تشریح", "ناروښانه برخې", "تایید"),
}

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LONG_DIGIT_RUN = re.compile(r"(?<!\w)(?:\d[ -]?){8,}\d(?!\w)")
_IDENTIFIER_CONTEXT = re.compile(
    r"(?i)(?:\b(?:id|identifier|card|account|reference|ref|passport|cnic|phone|mobile)\b)"
    r"(?:\s*(?:no\.?|number|#))?\s*[:#-]?\s*$"
)
_AMOUNT_CONTEXT = re.compile(
    r"(?i)(?:[$£€₨]\s*|\b(?:amount|total|balance|price|cost|fee|payment)\b[^\n.]{0,16})$"
)


def detect_language(text: str) -> Language:
    """Choose a language from the user's script, defaulting to English."""
    if _ARABIC_SCRIPT.search(text or ""):
        if re.search(r"(?i)\bps\b|پښتو|پشتو", text):
            return "ps"
        return "ur"
    return "en"


def hard_refusal(text: str, language: Language | None = None) -> str | None:
    """Return a short localized refusal for hard-blocked requests."""
    if _HARD_REFUSAL.search(text or ""):
        return REFUSAL[language or detect_language(text)]
    return None


def is_refusal_output(text: str) -> bool:
    """Recognize a short provider refusal without treating normal answers as refusals."""
    cleaned = (text or "").strip()
    if not cleaned or len(cleaned) > 160:
        return False
    folded = cleaned.casefold()
    if any(folded == value.casefold() for value in REFUSAL.values()):
        return True
    return "can't help" in folded or "cannot help" in folded or "معذرت" in cleaned


def mask_long_digits(text: str) -> str:
    """Mask long identifier-like digit runs in the explanation section only."""
    value = text or ""

    def replace(match: re.Match[str]) -> str:
        prefix = value[max(0, match.start() - 40) : match.start()]
        if _IDENTIFIER_CONTEXT.search(prefix):
            return "[number]"
        if _AMOUNT_CONTEXT.search(prefix):
            return match.group(0)
        return "[number]"

    return _LONG_DIGIT_RUN.sub(replace, value)


def refusal_result(language: Language, text: str) -> HelpResult:
    """Build a one-sentence refusal result with no disclaimer or sections."""
    return HelpResult(
        language=language,
        document_type="",
        translation_or_answer=text,
        explanation="",
        unclear="",
        disclaimer="",
        plain_text=text,
    )


def parse_help_text(raw: str, language: Language) -> HelpResult:
    """Parse tolerant five-section plain text into the display model."""
    text = (raw or "").strip()
    if not text or text.startswith("{") or text.startswith("```"):
        raise SafeApplicationError(UserMessageCode.CONTENT_UNAVAILABLE)
    if is_refusal_output(text):
        return refusal_result(language, text)

    sections = {name: [] for name in _LABELS_IN}
    current: str | None = None
    found_heading = False
    for line in text.splitlines():
        stripped = line.strip().lstrip("-*• ").strip()
        if not stripped:
            continue
        key = _match_label(stripped)
        if key:
            current = key
            found_heading = True
            remainder = _strip_label(stripped)
            if remainder:
                sections[key].append(remainder)
        else:
            # Keep unfamiliar headings and leading text instead of dropping it.
            sections[current or "translation_or_answer"].append(stripped)

    if not found_heading:
        sections["translation_or_answer"] = [text]

    cleaned = {name: "\n".join(lines).strip() for name, lines in sections.items()}
    cleaned["explanation"] = mask_long_digits(cleaned["explanation"])
    disclaimer = DISCLAIMER[language]
    if all(disclaimer not in value for value in cleaned.values()):
        cleaned["unclear"] = "\n".join(
            part for part in (cleaned["unclear"], disclaimer) if part
        ).strip()

    headings = _LABELS_OUT[language]
    rendered = []
    for heading, key in zip(headings, (*_LABELS_IN, "disclaimer")):
        value = disclaimer if key == "disclaimer" else cleaned[key]
        rendered.append(f"{heading}: {value or '—'}")
    return HelpResult(
        language=language,
        document_type=cleaned["document_type"],
        translation_or_answer=cleaned["translation_or_answer"],
        explanation=cleaned["explanation"],
        unclear=cleaned["unclear"].replace(disclaimer, "").strip(),
        disclaimer=disclaimer,
        plain_text="\n\n".join(rendered),
    )


def _match_label(line: str) -> str | None:
    heading_parts = re.split(r"[:：\u06d4]", line, maxsplit=1)
    heading = heading_parts[0]
    separator = len(heading_parts) > 1
    folded = heading.casefold().strip(" -*#0123456789.):-\u06d4\ufd9e")
    for key, labels in _LABELS_IN.items():
        for label in labels:
            normalized_label = label.casefold()
            if folded == normalized_label or folded.startswith(normalized_label):
                return key
    if separator:
        if re.search(r"\b(type|topic|document|paper|form|letter|bill|report)\b|موضوع|دستاویز|سند", folded):
            return "document_type"
        if re.search(r"\b(translation|translated|answer|response|result)\b|ترجمہ|جواب|ژباړه|ځواب", folded):
            return "translation_or_answer"
        if re.search(r"\b(simple|plain|easy|meaning|explain|explanation|summary)\b|وضاحت|تشریح|توضیح", folded):
            return "explanation"
        if re.search(r"\b(unclear|unknown|illegible|not readable|hard to read|missing)\b|غیر واضح|روښانه|ناروښانه", folded):
            return "unclear"
    return None


def _strip_label(line: str) -> str:
    match = re.match(r"^[^:：\u06d4]+\s*[:：\u06d4]\s*(.*)$", line)
    return match.group(1).strip() if match else ""
