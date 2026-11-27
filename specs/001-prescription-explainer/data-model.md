# Data Model: Prescription Explanation

This is a transient request/response model. The MVP does not persist these entities.

## Entities

### PrescriptionRequest

| Field | Type | Required | Validation |
|---|---|---:|---|
| image_bytes | bytes | Yes | Non-empty; within configured size limit; accepted image signature; decodes successfully; one image only. |
| media_type | enum | Yes | `image/jpeg`, `image/png`, or `image/webp`, determined from verified content rather than filename alone. |
| language | enum | Yes | `ur` or `ps`. |
| request_id | opaque identifier | Yes | Random per processing attempt; contains no patient information. |

### PrescriptionDetail

Represents one medicine entry and its individually assessed fields.

| Field | Type | Required | Validation |
|---|---|---:|---|
| medicine_name | ExtractedField | Yes | May be `confirmed` only when source evidence is present and unambiguous; otherwise `unclear` or `not_present`. |
| dosage | ExtractedField | Yes | Keep source text and value separate; do not convert units or fill absent quantities. |
| frequency | ExtractedField | Yes | Preserve a directly readable count or rate, such as times per day; never infer it. |
| timing | ExtractedField | Yes | Preserve directly readable time-of-day, meal relation, or schedule wording; do not infer it. |
| additional_instruction | ExtractedField | Yes | Always include the field. Use `status: not_present` with null source text, evidence, value, and issue when no additional instruction is written; include only directly readable instruction text otherwise. |

### ExtractedField

| Field | Type | Required | Validation |
|---|---|---:|---|
| status | enum | Yes | `confirmed`, `unclear`, or `not_present`. `not_present` means the source has no value for this field; it is not an uncertainty state. |
| source_text | string or null | Yes | Closest visible transcription; null only when no usable text is visible. |
| evidence | string or null | Yes | Source fragment supporting the value; `confirmed` requires non-empty evidence. |
| value | string or null | Yes | A normalized display value only when supported by evidence; no guessed completion. |
| issue | enum or null | Yes | `illegible`, `ambiguous`, `conflicting`, `unsupported`, or null. `not_present` fields have a null issue. |

### PrescriptionAnalysis

| Field | Type | Required | Validation |
|---|---|---:|---|
| request_id | opaque identifier | Yes | Must match current request. |
| image_status | enum | Yes | `readable`, `partially_readable`, `unreadable`, `not_prescription`, `multiple_prescriptions`, or `processing_failed`. |
| details | list[PrescriptionDetail] | Yes | Must not combine unrelated prescriptions; an empty list is valid for unreadable input. |
| explanation_language | enum | Yes | Must equal request language. |
| explanation | string or null | Yes | Describes only validated details; null if safe explanation is not possible. |
| needs_professional_confirmation | boolean | Yes | True if a medicine name, dosage, timing, or instruction is unclear/conflicting. |
| user_message_code | enum | Yes | Stable user-facing state; never contains raw provider diagnostics. |

### UserMessageCode

`success`, `partial_uncertainty`, `invalid_upload`, `unreadable_image`, `not_prescription`, `multiple_prescriptions`, `provider_unavailable`, `rate_limited`, `model_output_invalid`, `language_unavailable`, `processing_failed`.

## Relationships and Lifecycle

- One `PrescriptionRequest` yields at most one `PrescriptionAnalysis`.
- One analysis contains zero or more `PrescriptionDetail` entries.
- Each detail has independent field statuses so a legible medicine name does not imply that its dosage or timing is legible.
- Request bytes are transient input and are discarded after analysis/result replacement. The result remains in the active UI session only and is not saved to a history store.
- Deterministic validation can downgrade `confirmed` to `unclear`; no later stage can upgrade an unclear field without new source evidence.
