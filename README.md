# Nuskha Samjho

**A general document and question helper with a separate strict prescription-reading mode.** Ask a question or explain a non-prescription document in English, Urdu, or Pashto; prescription images use conservative structured checks. Validated answers can optionally be read aloud with ElevenLabs text-to-speech.

> **Verification status:** Gemini image analysis and ElevenLabs audio generation have not been verified with live provider requests. Automated tests mock provider responses; they do not establish image-reading or speech quality.

## Project overview

Nuskha Samjho is a Streamlit application with a general-purpose Google ADK helper for questions and documents, plus a separate strict prescription-analysis flow. General answers use five readable sections; prescription results use validated structured fields and keep unclear medicine or dosage details unresolved.

The app validates the image before sending it to Gemini. It checks the model's structured response locally and marks uncertain fields for confirmation. When a checked explanation is available and ElevenLabs is configured, the app can request speech audio and pass it to Streamlit's audio player.

## Problem and solution

Medicine names and directions on prescriptions may be hard to read. Misreading a dose or schedule can be unsafe. Nuskha Samjho is designed to make visible information easier to understand while exposing unclear fields instead of filling them in with guesses.

The model is instructed to preserve visible source wording, separate medicine name, dosage, frequency, timing, and additional instructions, and avoid diagnosis or treatment changes. The application validates the response shape and downgrades unsupported confirmed fields. This is not an independent OCR check: the source text and extraction both come from Gemini.

## Features

- Accepts text questions up to 4000 characters and one JPG, JPEG, PNG, or WEBP image per analysis.
- Validates image format, decodability, dimensions, and upload size before analysis.
- Sends the prompt and image bytes to a Google ADK agent backed by the configured Gemini model.
- Supports English, Urdu, and Pashto responses and explanations.
- Provides a multilingual chat interface with typed questions and browser-recorded voice questions; voice transcripts can be reviewed and edited before submission.
- Uses ElevenLabs Scribe v3 for speech-to-text in English, Urdu, and Pashto. **Voice recordings are sent to ElevenLabs for transcription** when the user records a question and ElevenLabs is configured.
- Routes clearly selected prescription images to strict analysis; uncertain images stay in the strict path rather than being treated as ordinary documents.
- Explains text or images the user identifies as non-prescription documents.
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
| Speech-to-text | ElevenLabs Scribe v3 REST API via `httpx` |
| Text-to-speech | ElevenLabs REST API via `httpx` (optional playback) |
| Settings | `.env` via `python-dotenv`, or Streamlit secrets |
| Package and environment management | `uv` |
| Tests | `pytest`, Streamlit `AppTest`, and synthetic fixtures with mocked provider boundaries |

## System architecture

The Streamlit app is the main user workflow. ADK Web is a separate local development interface to the same root agent; when using ADK Web directly, the Streamlit service's post-response validation is not part of that direct agent interaction.

```mermaid
flowchart TD
    U[User] --> S[Streamlit application]
    S -->|Recorded voice question| STT[ElevenLabs Scribe v3]
    STT -->|Editable transcript| S
    S -->|User reviews and submits| G[General helper]
    S -->|Text question| G[General helper]
    S -->|Image| I[Image validation and strict prescription check]
    I -->|Clearly non-prescription| G
    I -->|Prescription or uncertain| V[Validate structured prescription result]
    G --> H[Parse five-section human-readable answer]
    H --> D[Display validated answer]
    V -->|Confirmed fields and uncertainty| D
    D -->|Optional speech| T[ElevenLabs text-to-speech]
    T --> P[Checked MP3 in Streamlit player]
    I -->|Invalid image| X[Show user-safe error]
    G -->|Provider block or empty response| X
    H -->|Invalid or raw JSON output| X
    V -->|Invalid result| X
    X --> S
    W[Google ADK Web] -. root agent with strict prescription sub-agent .-> G
```

The MP3 response check verifies a plausible MPEG audio frame. It is not a full audio decoder or a live playback quality test.

## Application workflow

1. The user selects English, Urdu, or Pashto and chooses general help, prescription analysis, or strict checking for an uncertain image.
2. In general help, the user can type a question or record one in the chat input. Recorded audio is sent to ElevenLabs Scribe v3 with the selected language code. The returned transcript is shown in an editable field; the user must submit it before it is sent to the general helper. The user can also discard it.
3. Text questions go to the general helper; non-prescription documents go through the general document flow; prescription and uncertain images go through strict prescription analysis.
4. Uploaded bytes pass through the existing in-memory image validation. The image checks are shared across the image flows.
5. General provider text is parsed into the five-section `HelpResult` before display or speech. Prescription output is schema-validated, checked for evidence and script support, and downgraded when uncertain.
6. The user can request ElevenLabs text-to-speech for an available explanation. Prescription speech uses confirmed structured fields only; general-help speech uses the validated final answer, including its disclaimer. The returned MP3 bytes are checked and passed to `st.audio`.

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
│   ├── presentation.py                 # Display labels and speech text preparation
│   ├── domain/
│   │   ├── models.py                   # Request/result models and field states
│   │   ├── help.py                     # General-help parsing and safety rules
│   │   ├── errors.py                   # Safe application errors and messages
│   │   └── error_mapping.py            # Provider error mapping
│   ├── image_processing/validation.py  # In-memory image validation
│   ├── stt/service.py                  # ElevenLabs Scribe v3 speech-to-text
│   └── tts/service.py                  # ElevenLabs speech generation and MP3 check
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
- An ElevenLabs API key is needed for both recorded-question transcription and optional speech playback. Provider availability and account quotas depend on your existing account; this project does not assume paid access.

> **Voice privacy notice:** When a user records a voice question, the recording is uploaded to ElevenLabs Scribe for transcription. Review the transcript before submitting it to the chatbot. Do not record sensitive information unless you are comfortable sending the audio to ElevenLabs.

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
| `NUSKHA_GEMINI_MODEL` | No | Gemini model name; code default is `gemini-3.5-flash-lite`. Copying `.env.example` configures `gemini-3.8-flash` instead. |
| `NUSKHA_GEMINI_FALLBACK_MODELS` | No | Comma-separated fallback models; default `gemini-3.5-flash-lite,gemini-flash-lite-latest,gemini-flash-latest`. |
| `NUSKHA_GEMINI_TIMEOUT_SECONDS` | No | Gemini request timeout; default `60` seconds. |
| `NUSKHA_HELP_TEXT_CHARS` | No | Maximum length of a typed question; default and maximum are both `4000` characters. |
| `NUSKHA_MAX_UPLOAD_SIZE_MB` | No | Maximum upload size; default `10` MB. |
| `ELEVENLABS_API_KEY` | For voice input/playback | ElevenLabs API key for Scribe transcription and optional answer playback. Optional for typed questions and image analysis. |
| `ELEVENLABS_VOICE_ID` | No | ElevenLabs voice identifier; default is set in `.env.example`. |
| `ELEVENLABS_MODEL_ID` | No | ElevenLabs model identifier; default `eleven_v4`. |
| `ELEVENLABS_TIMEOUT_SECONDS` | No | Speech request timeout; default `30` seconds. |

The live compatibility and availability of the configured Gemini model, ElevenLabs Scribe service, ElevenLabs voice, and account quota have not been verified for this project. Automated tests do not contact either provider.

## Run the Streamlit application

From the repository root:

```bash
uv run streamlit run app.py
```

Open the local URL printed by Streamlit. To use Gemini for questions or images, configure `GOOGLE_API_KEY` using an account and access level you already have. Recorded questions are transcribed by ElevenLabs Scribe and require `ELEVENLABS_API_KEY`; optional answer playback uses the same key. The microphone control depends on browser support and permission.

## Deploy to Streamlit Community Cloud

1. Push the repository to GitHub (do not commit `.env`, `.streamlit/secrets.toml`, or ADK session data).
2. In Streamlit Community Cloud, create an app from that repository and select **Main file path**: `app.py`. The deployment installs the pinned dependencies from the root `requirements.txt`.
3. Add app secrets in Streamlit Cloud settings:

   ```toml
   GOOGLE_API_KEY = "your-google-api-key"
   ELEVENLABS_API_KEY = "your-elevenlabs-api-key" # required for voice input; also enables optional playback
   ```

4. Deploy. The app reads these values through Streamlit secrets/env config; no secrets should be in the repository. After deployment, allow microphone access in the browser to record a question. Recorded audio is sent to ElevenLabs for transcription, so configure that key only if you accept this data flow.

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

The suite covers image validation, typed prescription-result validation, ADK request orchestration with a mocked model boundary, error handling, Streamlit integration, general-help parsing, and mocked ElevenLabs behavior. Passing tests do not verify live Gemini image extraction, live translations, ElevenLabs transcription or audio generation, or browser/device recording and playback.

## Current limitations

- **Gemini Vision is not live-verified.** Earlier image requests returned provider errors or timed out; no successful live prescription extraction has been confirmed.
- **ElevenLabs speech is not live-verified.** Tests mock HTTP responses; transcription quality and the default voice's Urdu or Pashto pronunciation have not been assessed.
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
