"""Validated, transient request and result models for prescription reading."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from nuskha_samjho.domain.errors import UserMessageCode

Language = Literal["en", "ur", "ps"]


class FieldStatus(StrEnum):
    CONFIRMED = "confirmed"
    UNCLEAR = "unclear"
    NOT_PRESENT = "not_present"


class FieldIssue(StrEnum):
    ILLEGIBLE = "illegible"
    AMBIGUOUS = "ambiguous"
    CONFLICTING = "conflicting"
    UNSUPPORTED = "unsupported"


class ImageStatus(StrEnum):
    READABLE = "readable"
    PARTIALLY_READABLE = "partially_readable"
    UNREADABLE = "unreadable"
    NOT_PRESCRIPTION = "not_prescription"
    MULTIPLE_PRESCRIPTIONS = "multiple_prescriptions"
    PROCESSING_FAILED = "processing_failed"


class _CheckedResultModel(BaseModel):
    """Strict immutable model for locally checked extraction results."""

    model_config = ConfigDict(extra="forbid", frozen=True)

class ExtractedField(_CheckedResultModel):
    """One independently assessed value read from the prescription."""

    status: FieldStatus
    source_text: str | None
    evidence: str | None
    value: str | None
    issue: FieldIssue | None

    @model_validator(mode="after")
    def validate_status_values(self) -> "ExtractedField":
        if self.status is FieldStatus.CONFIRMED:
            if not self.source_text or not self.evidence or not self.value:
                raise ValueError("Confirmed fields require source text, evidence, and a value.")
            if self.issue is not None:
                raise ValueError("Confirmed fields cannot have an unresolved issue.")
        elif self.status is FieldStatus.NOT_PRESENT:
            if any(value is not None for value in (self.source_text, self.evidence, self.value, self.issue)):
                raise ValueError("Fields marked not_present must contain only null values.")
        elif self.value is not None or self.issue is None:
            raise ValueError("Unclear fields require a reason and cannot expose a guessed value.")
        return self


class PrescriptionDetail(_CheckedResultModel):
    """A medicine entry, with independent fields for each instruction."""

    medicine_name: ExtractedField
    dosage: ExtractedField
    frequency: ExtractedField
    timing: ExtractedField
    additional_instruction: ExtractedField


class PrescriptionRequest(BaseModel):
    """A single image and language selection for one processing attempt."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    image_bytes: bytes = Field(repr=False, min_length=1)
    media_type: Literal["image/jpeg", "image/png", "image/webp"]
    language: Language
    request_id: str = Field(default_factory=lambda: uuid4().hex, min_length=1)


class PrescriptionAnalysis(_CheckedResultModel):
    """The checked result displayed for the current request only."""

    request_id: str = Field(min_length=1)
    image_status: ImageStatus
    details: list[PrescriptionDetail]
    explanation_language: Language
    explanation: str | None
    needs_professional_confirmation: bool
    user_message_code: UserMessageCode

    @field_validator("needs_professional_confirmation", mode="before")
    @classmethod
    def always_require_professional_confirmation(cls, _value: object) -> bool:
        """Never accept a prescription result that removes the confirmation warning."""
        return True

    @model_validator(mode="after")
    def require_confirmation_for_unclear_fields(self) -> "PrescriptionAnalysis":
        for detail in self.details:
            fields = (
                detail.medicine_name,
                detail.dosage,
                detail.frequency,
                detail.timing,
                detail.additional_instruction,
            )
            if any(field.status is FieldStatus.UNCLEAR for field in fields):
                if not self.needs_professional_confirmation:
                    raise ValueError("Unclear prescription fields require professional confirmation.")
                break
        return self


class HelpResult(_CheckedResultModel):
    """A checked plain-text answer for general help mode."""

    language: Language
    document_type: str
    translation_or_answer: str
    explanation: str
    unclear: str
    disclaimer: str
    plain_text: str
