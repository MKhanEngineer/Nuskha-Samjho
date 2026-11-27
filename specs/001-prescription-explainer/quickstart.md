# Quickstart and Validation

The runtime uses a Google ADK root agent backed by Gemini Vision, with validated transient results and optional ElevenLabs speech. Streamlit and ADK Web use the same agent-backed service.

1. Install Python 3.11–3.14 and `uv`.
2. Run `uv sync --extra dev`.
3. If `.env` does not exist, copy `.env.example` to `.env`; configure `GOOGLE_API_KEY` and set `ELEVENLABS_API_KEY` for speech.
4. Run `uv run pytest -q`.
5. Launch ADK Web with `uv run adk web src/nuskha_samjho/agent --no_use_local_storage` or the Streamlit UI with `uv run streamlit run app.py`.

The automated tests cover image validation, ADK orchestration with mocked model responses, conservative evidence checking, typed result handling, Streamlit flow, and mocked ElevenLabs behavior. Live Gemini extraction and live ElevenLabs output require valid credentials and network access. Verify all extracted instructions with a pharmacist or doctor.
