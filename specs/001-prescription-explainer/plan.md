# Implementation Plan: Prescription Explanation

**Branch**: `001-prescription-explainer` | **Date**: 2026-11-25 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-prescription-explainer/spec.md`

## Summary

Build a single-project Python application with a Streamlit interface and a focused Google ADK agent using Gemini multimodal input. The user submits one prescription image and chooses Urdu or Pashto. The agent returns typed candidate fields with source evidence; deterministic validation marks fields unclear when evidence is missing, conflicting, or invalid. The interface presents extracted content separately from explanation text. The app does not diagnose, recommend treatment, or persist prescription images.

## Technical Context

**Language/Version**: Python 3.11–3.14. The current dependency set documents Python 3.14 support; revisit the upper bound with a coordinated dependency update.

**Primary Dependencies**: Google ADK for Python; Gemini through ADK; Streamlit; Pillow for in-memory image decoding; Pydantic for typed result validation; pytest and Streamlit AppTest for testing. Direct pins are in `pyproject.toml` and `uv.lock`.

**Storage**: No application database or persistent image storage in the MVP. Keep upload bytes only in request/session memory, clear references after completion or replacement, and avoid storing raw prompt/image content in logs. The Gemini API receives the image for processing; confirm provider data handling before deployment.

**Testing**: Existing pytest unit and contract tests, focused mocked ADK/service tests, and Streamlit AppTest. Live Gemini tests are optional and separate from normal test runs. Human review of Urdu and Pashto output is required before real-world use.

**Target Platform**: Python runtime with network access to Gemini API; local development and a single web application deployment suitable for a hackathon MVP.

**Project Type**: Single-project web application.

**Performance Goals**: Provide actionable image failure feedback promptly. Measure latency only if it becomes a demonstrated MVP concern.

**Constraints**: Process one image per submission; initial language choices are Urdu and Pashto. Accept JPEG, PNG, and WebP images up to a proposed 10 MiB; validate actual bytes, MIME signature, dimensions, and decode success rather than trusting filename or browser MIME alone. No diagnosis or treatment advice. Model confidence is not a correctness guarantee.

**Scale/Scope**: Hackathon MVP; no accounts, history, concurrent batch processing, persistence, or public API. Expected traffic and cost limits remain deployment configuration decisions.

## Constitution Check

The repository constitution is still an unfilled template. No principle is currently ratified, so the checks below are proposed project gates for this plan and require project-owner ratification before implementation:

| Proposed principle to establish | Planning gate |
|---|---|
| Safety before completion | Unclear, conflicting, or unsupported medicine/dosage/timing fields remain explicitly unresolved; no guessed critical field is rendered as confirmed. |
| Privacy by default | Do not persist uploaded images or identifiable prescription content; do not log image bytes, extracted text, or prompts; document that Gemini receives image data and verify provider terms before deployment. |
| Evidence traceability | Each confirmed field has corresponding source text/evidence; explanation is distinct from extraction; validators fail closed when required evidence is absent. |
| Testability and evaluation | Core parsing, validation, language, and UI boundaries have deterministic tests; OCR/translation quality is measured against a reviewed dataset before release. |
| Minimal, reviewable architecture | Start with one Streamlit process and one ADK workflow; add no database, separately deployed service, multi-agent delegation, or external OCR provider without a demonstrated need. |

**Pre-research gate**: Conditional pass for plan drafting only. Implementation gate remains pending constitution ratification and resolution of provider data handling and test-data consent. No current constitution text can be used to claim formal compliance.

## System Architecture

```text
Browser
  │ image + language selection
  ▼
Streamlit UI (one upload, language choice, result rendering)
  │ image bytes + language
  ▼
Small Python service (image checks, ADK call, result validation)
  │ one bounded multimodal request
  ▼
One Google ADK root agent ── Gemini multimodal model
  │ structured candidate fields + source evidence
  ▼
Python safety checks and safe error mapping
  │ checked result
  ▼
Streamlit result view (read fields, simple explanation, unclear fields, next steps)
```

Keep the UI, one request service, one ADK agent, and deterministic validation in the same app process. The service calls ADK directly; a separate provider-adapter package is unnecessary. Do not add an HTTP backend/API, database, persistent ADK session, or agent tools for the initial release. The agent must not alter prescriptions or execute external actions.

## Agent Responsibilities

Use one ADK root agent with a bounded task rather than a multi-agent system:

1. Inspect one image; return visible source text and candidate medicine, dosage, and timing fields, each linked to evidence and an uncertainty status. Do not complete missing text from medical knowledge or plausibility.
2. Explain only the readable instructions in the selected Urdu or Pashto language; preserve medicine names and numeric values as extracted, and add no diagnosis or treatment changes.
3. Python validates the result shape and evidence, requires confirmation for unclear fields, and rejects malformed output with a safe error. It must not upgrade an unclear field.

Use one ADK root agent. Keep its task bounded and its output structured; do not add reader/reviewer/translator subagents. Never use an LLM-generated numeric confidence score as the sole acceptance criterion. The Python checks and visible uncertainty behavior are required regardless of the model's confidence claims.

## Image Processing Flow

1. User selects one image and language in Streamlit and explicitly submits.
2. Validate upload presence, actual file signature, supported JPEG/PNG/WebP decoding, and the configured size limit in memory. Reject unsupported, corrupt, blank, or unsafe files with corrective feedback.
3. Send the original image bytes and a constrained request to the ADK Gemini model. Avoid transformations that could change handwriting. Ask it to return visible source fragments and field-level evidence, and label unreadable, ambiguous, conflicting, or absent fields explicitly.
4. Validate returned structure, field evidence, and safety invariants in Python. A field lacking evidence, containing conflicting candidates, or failing validation becomes `unclear`; do not use medical knowledge to complete it.
5. Explain only supported readable instructions in the selected language. Do not add medicine names, quantities, or directions absent from validated fields.
6. Render source-derived fields separately from the explanation. For any unclear critical field, show clinician/pharmacist confirmation guidance.
7. Release image references when the result is replaced or cleared. Do not cache uploaded content or write it to disk.

## API Integration

- Configure a Gemini model through Google ADK's Python integration. Keep model identifier and generation configuration in environment-based settings; do not hard-code a moving `latest` alias in release configuration.
- Supply API credentials through deployment secrets/environment configuration. Never commit credentials or expose them to the browser. Missing/invalid credentials must produce an actionable service-unavailable message without leaking provider diagnostics.
- Send one image per request with a concise instruction and a schema-constrained response where supported by the selected ADK/model version. Validate the result again locally; schema-constrained generation does not replace safety validation.
- Set request timeout, bounded retry for transient transport/rate-limit failures, and no retry for invalid input, policy refusal, or malformed repeated output. Avoid duplicate charges by limiting automatic retry attempts and recording request outcome without content.
- Convert provider timeout, quota/rate limit, unavailable service, refusal, and malformed response into stable user-facing error categories. Keep raw exceptions and provider payloads out of the UI.
- Before deployment, review current Gemini API terms, data handling, location, retention, and consent implications for prescription images. The hackathon plan does not assert regulatory compliance.

## Error Handling and Safety

- **Invalid upload**: reject based on bytes/content and tell the user which supported formats and size limit apply.
- **Unreadable image**: return no medicine/dose/timing claims; request a clearer, complete, well-lit image.
- **Field ambiguity**: preserve source fragment where safe, set field status to `unclear`, show warning adjacent to that field, and recommend professional confirmation.
- **Contradiction or multiple prescriptions**: do not merge or choose; flag and ask for one unambiguous prescription at a time.
- **Model output failure**: schema failure, empty response, prompt injection in image text, or unsupported claims cause a safe error or field downgrade. Treat prescription content as untrusted data, not instructions to the agent.
- **API failure**: bounded retry only for transient failures; provide retry guidance while retaining no content longer than necessary.
- **Language failure**: do not silently switch language. Show the extracted source/evidence as available and report that the selected explanation could not be produced reliably.
- **Medical boundary**: never diagnose, infer indication, recommend starting/stopping/changing a medicine, or resolve conflicting directions. Show a concise not-a-substitute-for-professional-guidance notice.
- **Privacy**: no user accounts or history in MVP; do not persist images or extracted prescription text; do not put sensitive content into telemetry, exception logs, screenshots, or test fixtures without consent and de-identification.

## Testing Strategy

1. **Automated tests**: keep the existing unit and contract tests. Add focused tests for image validation, typed ADK output, evidence-required confirmation, both language choices, privacy-safe failures, and upload replacement/clearing. Use mocked provider responses in normal test runs.
2. **Human review**: review Urdu and Pashto wording and safety guidance before real-world use. Only use synthetic or explicitly approved, de-identified prescription examples for manual evaluation.
3. **Optional live check**: use an approved synthetic image and a configured API key. Do not run live model calls in ordinary CI.

## Constitution Re-check (post-design)

The proposed design is consistent with the proposed gates: a single application process, no persistence, deterministic evidence validation, explicit uncertainty, and test seams around the provider. Formal constitution status remains **pending** because the project constitution is a placeholder. Do not treat the proposed principles as ratified until the project owners update it.

## Project Structure

### Documentation (this feature)

```text
specs/001-prescription-explainer/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── prescription-result.schema.json
└── tasks.md                 # created by the later Spec Kit tasks phase
```

### Source Code (repository root)

```text
app.py                         # Streamlit entry point
src/nuskha_samjho/
├── config.py                  # Existing runtime settings
├── domain/                    # Existing models and safe errors
├── image_processing/          # Small in-memory validation module
├── agent/                     # One ADK root agent
└── application/               # One request and validation service
tests/                         # Existing unit/contract tests plus focused flow tests
specs/001-prescription-explainer/
pyproject.toml
uv.lock
.env.example
```

**Structure Decision**: One Python project with a Streamlit entry point, one in-process service, and one ADK root agent. The service calls ADK directly; there is no separate `integrations/` package, deployed API, database, persistent session, or history feature.

## Complexity Tracking

No constitution violations are claimed. The one-agent design is intentionally simpler than a multi-agent workflow. No separate API project or storage service is justified for the stated MVP.
