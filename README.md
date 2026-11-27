# Nuskha Samjho

Nuskha Samjho is a prescription-reading assistant that explains readable prescription instructions in Urdu or Pashto. It shows uncertainty clearly and does not guess medicine names or dosage values.

## Development setup

The project targets Python 3.11 through 3.14. Use an isolated environment and the committed dependency pins:

```bash
uv sync --extra dev
uv run pytest
```

To provide a Gemini API key locally, set `GOOGLE_API_KEY` in your shell or in the ignored `.streamlit/secrets.toml`. Never put a real key in `.env.example`, source files, screenshots, logs, or commits. `.env.example` documents the supported variable names only.

Run the Streamlit app with:

```bash
uv run streamlit run app.py
```

Configure `GOOGLE_API_KEY` locally or through `.streamlit/secrets.toml` before submitting an image. The optional ElevenLabs Listen button appears when `ELEVENLABS_API_KEY` is configured in `.env` or Streamlit secrets; voice and model IDs can be set with `ELEVENLABS_VOICE_ID` and `ELEVENLABS_MODEL_ID`. The default TTS model is `eleven_v3`, which [ElevenLabs lists as supporting Urdu and Pashto](https://elevenlabs.io/docs/help-center/other/what-languages-do-you-support); the default Rachel voice is English-labelled and has not been verified for either language. Set a voice ID verified for your use before relying on its Urdu or Pashto speech. Images are validated and sent in memory for the current request; they are not written to disk.

## Verification status

The offline unit and contract suite uses synthetic images and mocked provider responses. It checks supported image formats and upload limits, response validation in Urdu and Pashto, fail-closed handling of unsupported field values, and ElevenLabs request/error handling. It does not establish real OCR accuracy, translation quality, or live audio quality. Live checks require the relevant credentials and an approved synthetic prescription image; Urdu and Pashto output also needs fluent-speaker review before real-world use.

Last local verification (2026-11-27): `uv run pytest -q` passed 62 tests. Streamlit started on a local port and `/_stcore/health` returned `ok`. Gemini and ElevenLabs credentials were unavailable, so provider-backed checks were not run. See [quickstart validation](specs/001-prescription-explainer/quickstart.md) for the checks and remaining release gates.

## Project layout

- `app.py`: Streamlit entry point.
- `src/nuskha_samjho/domain/`: typed request/result models and safe errors.
- `src/nuskha_samjho/agent/`: one Google ADK root agent using Gemini.
- `src/nuskha_samjho/image_processing/`: in-memory image validation.
- `src/nuskha_samjho/application/`: request orchestration and response validation.
- `specs/001-prescription-explainer/`: project specification and design artifacts.

The app will call ADK from the in-process service. It does not need a separate Gemini adapter package, backend API, database, or agent delegation for the MVP.
