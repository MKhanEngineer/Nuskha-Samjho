# Quickstart and Validation Guide

This guide records repeatable local checks and distinguishes offline verification from checks that need a live provider.

## Prerequisites

- Python version pinned by the implementation plan.
- Project dependencies installed from the eventual lock file.
- A Gemini API credential available through a local environment or Streamlit secret configuration; never commit it.
- Synthetic or consented/de-identified test prescription images. Do not use real personal prescriptions in source control.

## Local Checks

1. Run `uv run pytest -q`. On 2026-11-27 the complete offline suite passed: 62 tests, with no skips. Image checks and prescription-service tests use synthetic images and mocked Gemini responses; both `ur` and `ps` request/response paths are covered.
2. Start the UI with `uv run streamlit run app.py`. On 2026-11-27 the server started and its `/_stcore/health` endpoint returned `ok`. The UI was not exercised through a browser upload in this environment.
3. Set `GOOGLE_API_KEY` locally or in `.streamlit/secrets.toml` and submit an approved synthetic image to test live Gemini extraction. This was not run during the 2026-11-27 verification because no key or secret file was available.
4. Set `ELEVENLABS_API_KEY` to enable voice generation. Mocked API request, success, timeout, authentication, rate-limit, server-error, and empty-response behavior are covered by tests. A live audio request was not run because no key was available.

## Release Readiness Checks

- Urdu and Pashto explanations reviewed by fluent speakers.
- Health-domain reviewer confirms the safety copy and no unsupported treatment advice.
- Privacy check confirms no image or extracted text is written to disk, persisted in application history, or included in logs/telemetry.
- Gemini provider data handling, image limits, and deployment configuration reviewed before real prescription processing.
- Representative image latency and model/API costs measured; thresholds agreed before release.

For result fields and validation semantics, see [data-model.md](data-model.md) and [contracts/prescription-result.schema.json](contracts/prescription-result.schema.json).
