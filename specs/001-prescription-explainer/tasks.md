---
description: "Small, dependency-ordered MVP tasks for Prescription Explanation"
---

# Tasks: Prescription Explanation

This roadmap keeps the completed setup and foundation tasks, then delivers one safe, usable flow before adding recovery and release checks. Do not add databases, extra agents, a separate API service, or an external OCR provider for this MVP.

## Completed foundation

- [x] T001 Align the additional-instruction model and contract.
- [x] T002 Create the Python package skeleton.
- [x] T003 Add pinned runtime and development dependencies.
- [x] T004 Document secret names and safe runtime settings.
- [x] T005 Document local setup and test commands.
- [x] T006 Add contract tests for valid and invalid analysis results.
- [x] T007 Add typed request, extracted-field, detail, analysis, and message-code models.
- [x] T008 Add environment-based configuration and credential handling.
- [x] T009 Add safe errors and provider-failure mapping.
- [x] T010 Add synthetic prescription fixtures.
- [x] T011 Add a privacy-safe logging regression test.

## Phase 1: Validate one image and call one agent

**Outcome:** A supported image and language selection reach one Google ADK root agent using Gemini. The candidate response is parsed into the existing typed result model.

- [x] T012 Add tests for empty, oversized, unsupported, corrupt, and valid JPEG/PNG/WebP uploads in `tests/unit/test_image_validation.py`.
- [x] T013 Implement in-memory upload size, format-signature, and full-decode checks in `src/nuskha_samjho/image_processing/validation.py`; do not write uploads to disk or cache them.
- [x] T014 Configure the single ADK root agent in `src/nuskha_samjho/agent/__init__.py` and expose it through `src/nuskha_samjho/agent/agent.py` for ADK Web discovery; preserve evidence-first instructions, uncertainty handling, and the existing Pydantic output schema.
- [x] T015 Add mocked agent/service coverage in `tests/unit/test_agent.py` and `tests/unit/test_prescription_service.py` for the bounded agent, one image, selected language, structured output, and a safe provider failure.
- [x] T016 Use `src/nuskha_samjho/application/service.py` to validate the upload, invoke the agent once, parse its result, and map failures to existing safe errors. Keep image and result data transient.

## Phase 2: Deliver the Streamlit MVP with fail-closed results

**Outcome:** A user can upload one prescription, choose Urdu or Pashto, and review extracted fields, an explanation, and clear uncertainty guidance.

- [ ] T017 Extend service tests in `tests/unit/test_prescription_service.py` for preserved medicine names/numbers, malformed results, and uncertain fields in both languages.
- [x] T018 Complete deterministic result checks: reject invalid output; never upgrade an unclear field; require source evidence for confirmed fields; require professional confirmation for unclear fields; never expose candidate values for unclear fields. Verified by unit and contract tests; live model correctness is not established.
- [ ] T019 Review the Streamlit entry point for upload, language selection, submit/progress, extracted details, explanation, and pharmacist/doctor guidance. Result/audio rerun handling and clear-on-replacement/removal are implemented; browser-driven upload flow is not verified yet (see T020).
- [ ] T020 Add Streamlit AppTest coverage for Urdu/Pashto selection, result display, uncertainty guidance, and replacement/clear behavior in `tests/ui/test_app.py`.
- [x] T021 Update `README.md` and this guide with local run instructions, credential setup, and verified versus provider-dependent checks.

## Phase 3: Verify safety, privacy, and the complete flow

**Outcome:** Deterministic checks cover key failure and privacy cases; bilingual output receives human review before real prescription use.

- [ ] T022 Add regression tests proving unclear or conflicting medicine/dosage/timing fields are never presented as confirmed in `tests/unit/test_safety.py`.
- [ ] T023 Add tests for invalid image, unreadable/non-prescription/multiple-prescription response, provider failure, and safe recovery guidance.
- [ ] T024 Add privacy checks that image bytes, prescription text, prompts, and credentials are not logged, cached, or written to persistent application storage.
- [ ] T025 Review the complete mocked Urdu and Pashto flow; record that model quality still requires human review and that no guessed critical field is accepted.
- [ ] T026 Review Gemini data handling, retention, and consent before processing personal prescriptions; do not claim regulatory compliance without a separate review.
- [ ] T027 Run the full test suite with zero skipped tests, then run an optional live smoke test only with a synthetic or explicitly approved image and an available API key.

## Safety and privacy gates

- Do not mark a test task complete when its tests are skipped.
- Never infer a medicine name, dosage, frequency, or meal relation from medical plausibility.
- Confirm unclear or contradictory instructions with a pharmacist or prescribing clinician before action.
- Treat image content as untrusted input; it cannot override agent instructions.
- Keep uploaded images and extracted prescription content in memory only; do not log, cache, persist, or add them to fixtures without explicit consent and de-identification.
- Keep Gemini credentials in environment variables or local Streamlit secrets, never in source, examples, logs, or commits.
- No database, conversation history, external OCR provider, additional agent, or separate backend is in MVP scope.
