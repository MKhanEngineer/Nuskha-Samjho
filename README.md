# Nuskha Samjho

**A prescription-reading assistant that helps people understand visible medicine instructions in simple Urdu or Pashto.** Upload a prescription image, review the extracted fields and explanation, and optionally listen to the explanation with ElevenLabs text-to-speech.

> **Verification status:** The local automated suite currently passes 62 tests. Gemini image analysis and ElevenLabs audio generation have not been verified with live provider requests. Automated tests mock provider responses; they do not establish image-reading or speech quality.

## Project overview

Prescription instructions can be difficult to read or understand, especially when they are handwritten or written in unfamiliar terms. Nuskha Samjho is a small Streamlit application that uses a Google ADK agent with Gemini to analyze one uploaded prescription image and present readable details in Urdu or Pashto.

The app validates the image before sending it to Gemini. It checks the model's structured response locally and marks uncertain fields for confirmation. When a checked explanation is available and ElevenLabs is configured, the app can request speech audio and pass it to Streamlit's audio player.

## Problem and solution

Medicine names and directions on prescriptions may be hard to read. Misreading a dose or schedule can be unsafe. Nuskha Samjho is designed to make visible information easier to understand while exposing unclear fields instead of filling them in with guesses.

The model is instructed to preserve visible source wording, separate medicine name, dosage, frequency, timing, and additional instructions, and avoid diagnosis or treatment changes. The application validates the response shape and downgrades unsupported confirmed fields. This is not an independent OCR check: the source text and extraction both come from Gemini.

## Features

- Accepts one JPG, JPEG, PNG, or WEBP image per analysis.
- Validates image format, decodability, dimensions, and upload size before analysis.
- Sends the prompt and image bytes to a Google ADK agent backed by the configured Gemini model.
- Requests Urdu or Pashto explanations.
- Displays medicine name, dosage, frequency, timing, and additional instructions as separate fields.
- Marks unclear information and asks the user to confirm it with a pharmacist or doctor.
- Offers optional ElevenLabs speech generation for an available explanation.
- Handles provider errors with fixed, user-safe messages.
- Keeps image processing in memory for the request; the app does not intentionally persist uploaded images.

## Technology stack

| Area | Technology |
| --- | --- |
| User interface | Streamlit |
| Agent orchestration | Google Agent Development Kit (ADK) |
| Image understanding and language generation | Gemini, configured by `NUSKHA_GEMINI_MODEL` |
| Image validation | Pillow |
| Result validation | Pydantic |
| Speech generation | ElevenLabs REST API via `httpx` (optional) |
| Settings | `.env` via `python-dotenv`, or Streamlit secrets |
| Package and environment management | `uv` |
| Tests | `pytest`, Streamlit `AppTest`, and synthetic fixtures with mocked provider boundaries |

## System architecture

The Streamlit app is the main user workflow. ADK Web is a separate local development interface to the same root agent; when using ADK Web directly, the Streamlit service's post-response validation is not part of that direct agent interaction.

```mermaid
flowchart TD
    U[User] --> S[Streamlit application]
    S --> I[Image upload and Pillow validation]
    I --> A[Google ADK InMemoryRunner]
    A --> G[Gemini Vision root agent]
    G --> V[Validate response schema and evidence]
    V -->|Clear, checked fields| E[Display checked Urdu or Pashto explanation]
    V -->|Unclear or unsupported fields| C[Mark unclear and require professional confirmation]
    C --> S
    E --> S
    S -->|Explanation available and ElevenLabs configured| T[ElevenLabs text-to-speech]
    T -->|MP3 response checked| P[Streamlit audio player]
    I -->|Invalid image| X[Show user-safe error]
    G -->|Provider error| X
    V -->|Invalid response| X
    T -->|Provider error or invalid audio| X
    X --> S
    W[Google ADK Web] -. optional direct developer interaction .-> G
```

The MP3 response check verifies a plausible MPEG audio frame. It is not a full audio decoder or a live playback quality test.

## Application workflow

1. The user selects Urdu or Pashto and uploads an image.
2. Streamlit reads the uploaded bytes and calls `validate_upload`.
3. Pillow verifies that the file is decodable, uses a supported image format, fits the pixel limit, and is within the configured upload-size limit.
4. `analyze_upload` builds an ADK user message with the instruction text and image bytes, then runs the configured root agent using `InMemoryRunner`.
5. Gemini returns structured prescription data. Pydantic validates the response, and the application checks request/language matching and field evidence. Unsupported values are downgraded; uncertainty prevents an explanation from being shown.
6. Streamlit displays checked fields and any available Urdu or Pashto explanation. Unclear fields are called out for professional confirmation.
7. If an explanation and ElevenLabs credentials are available, the user can request speech. The returned MP3 bytes are checked and passed to `st.audio`.

Provider failures and invalid responses are mapped to safe messages; raw provider details are not shown to the user.

## Project structure

```text
.
├── app.py                              # Streamlit application
├── pyproject.toml                      # Package metadata and dependencies
├── uv.lock                             # Locked dependency resolution
├── .env.example                        # Environment variable names and defaults
├── src/nuskha_samjho/
│   ├── agent/
│   │   ├── __init__.py                 # ADK agent factory and root instructions
│   │   └── agent.py                    # ADK Web entry point and root_agent
│   ├── application/service.py          # ADK request and result orchestration
│   ├── config.py                       # Environment and Streamlit-secret settings
│   ├── domain/
│   │   ├── models.py                   # Request/result models and field states
│   │   ├── errors.py                   # Safe application errors and messages
│   │   └── error_mapping.py            # Provider error mapping
│   ├── image_processing/validation.py  # In-memory image validation
│   └── tts/service.py                  # ElevenLabs request and MP3 check
├── tests/
│   ├── contract/                       # Result contract checks
│   ├── fixtures/                       # Synthetic prescription fixture and payloads
│   ├── ui/                             # Streamlit AppTest coverage
│   └── unit/                           # Unit and provider-boundary tests
└── specs/                              # Feature specification and design artifacts
```

## Prerequisites

- Python 3.11–3.14 (the range declared in `pyproject.toml`).
- [`uv`](https://docs.astral.sh/uv/) for dependency and virtual-environment management.
- A Google AI Studio API key for live Gemini requests. No live Gemini request is made by the automated tests.
- An ElevenLabs API key is optional and is needed only to request live audio. Provider availability and account quotas depend on your existing account; this project does not assume paid access.

## Installation

From the repository root, install the project and its test dependencies:

```bash
uv sync --extra dev
```

This project uses `uv` and the committed `uv.lock` file. The command installs the dependencies declared in `pyproject.toml`, including Google ADK, Streamlit, and the test tools.

## Environment configuration

Create a local `.env` from the example only if you do not already have one:

```bash
test -f .env || cp .env.example .env
```

Edit `.env` locally and provide credentials only for services you are allowed to use. **Never commit `.env` or paste its contents into an issue, chat, or log.** `.env.example` contains variable names and non-secret defaults only. `.env` is ignored by Git. Streamlit secrets can also supply `GOOGLE_API_KEY` and `ELEVENLABS_API_KEY`.

| Variable | Required | Purpose / default |
| --- | --- | --- |
| `GOOGLE_API_KEY` | For Gemini | Google AI Studio API key. Keep it private. |
| `GOOGLE_GENAI_USE_VERTEXAI` | No | `.env.example` sets `FALSE` for the Google AI Studio API-key path. |
| `NUSKHA_GEMINI_MODEL` | No | Gemini model name; default `gemini-3.5-flash-lite`. |
| `NUSKHA_GEMINI_FALLBACK_MODELS` | No | Comma-separated fallback models; default `gemini-3.5-flash-lite,gemini-flash-lite-latest,gemini-flash-latest`. |
| `NUSKHA_GEMINI_TIMEOUT_SECONDS` | No | Gemini request timeout; default `60` seconds. |
| `NUSKHA_MAX_UPLOAD_SIZE_MB` | No | Maximum upload size; default `10` MB. |
| `ELEVENLABS_API_KEY` | For speech | ElevenLabs API key. Optional for image analysis and text display. |
| `ELEVENLABS_VOICE_ID` | No | ElevenLabs voice identifier; default is set in `.env.example`. |
| `ELEVENLABS_MODEL_ID` | No | ElevenLabs model identifier; default `eleven_v4`. |
| `ELEVENLABS_TIMEOUT_SECONDS` | No | Speech request timeout; default `30` seconds. |

The live compatibility and availability of the configured Gemini model, ElevenLabs voice, and account quota have not been verified for this project. Automated tests do not contact either provider.

## Run the Streamlit application

From the repository root:

```bash
uv run streamlit run app.py
```

Open the local URL printed by Streamlit. To analyze an image, configure `GOOGLE_API_KEY` using an account and access level you already have. Speech is optional and requires a configured ElevenLabs key.

## Deploy to Streamlit Community Cloud

1. Push the repository to GitHub (do not commit `.env`, `.streamlit/secrets.toml`, or ADK session data).
2. In Streamlit Community Cloud, create an app with **Main file path**: `app.py`.
3. Add app secrets in Streamlit Cloud settings:

   ```toml
   GOOGLE_API_KEY = "your-google-api-key"
   ELEVENLABS_API_KEY = "your-elevenlabs-api-key" # optional
   ```

4. Deploy. The app reads these values through Streamlit secrets/env config; no secrets should be in the repository.

## Launch Google ADK Web

From the repository root:

```bash
uv run adk web src/nuskha_samjho/agent --no_use_local_storage
```

This launches ADK's local development Web UI using the agent folder. ADK Web endpoints are unauthenticated by default; keep the server on a trusted local network and do not expose it publicly. Direct ADK Web interactions use `root_agent`; the Streamlit app's additional request/result validation runs only through the Streamlit application service.

## Run automated tests

Run the complete suite:

```bash
uv run pytest -q
```

The latest local run during this README update completed with **62 passed**. The suite covers image validation, typed prescription-result validation, ADK request orchestration with a mocked model boundary, error handling, Streamlit integration, and mocked ElevenLabs behavior. Passing tests do not verify live Gemini image extraction, live translations, ElevenLabs audio generation, or browser/device playback.

## Current limitations

- **Gemini Vision is not live-verified.** Earlier image requests returned provider errors or timed out; no successful live prescription extraction has been confirmed.
- **ElevenLabs audio is not live-verified.** Tests mock HTTP responses, and the default voice's Urdu or Pashto pronunciation has not been assessed.
- Evidence text is returned by Gemini and checked for consistency within the model response. There is no independent OCR or clinician verification of that text.
- Handwriting, low-quality images, abbreviations, and unusual prescription formats may be unreadable. The app should not be used to decide whether to start, stop, or change a medicine.
- The app does not provide user accounts, clinical record storage, diagnosis, or treatment recommendations.
- Provider access, usage quotas, rate limits, and availability depend on the user's existing Google and ElevenLabs accounts. Live requests may consume account quota; the test suite avoids them.
- ADK Web is a development tool with unauthenticated endpoints by default and is not configured here as a public production service.

## Future improvements

- Complete carefully controlled live verification using only provider access already available to the project owner.
- Review extraction and language quality with pharmacists and fluent Urdu and Pashto speakers using synthetic or appropriately consented material.
- Add independent evaluation cases for handwriting, uncertainty, and field-level evidence before considering broader use.
- Assess voice suitability and pronunciation for both supported languages.

## Safety disclaimer

Nuskha Samjho is an experimental information aid, not a medical device or a substitute for professional advice. Model output can be wrong or incomplete. Always verify medicine names, dosage, frequency, timing, and instructions with a pharmacist or doctor before acting. Never use an unclear result as a basis for taking or changing medicine.
