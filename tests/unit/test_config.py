from nuskha_samjho.config import load_settings


def test_reads_gemini_and_optional_tts_settings():
    settings = load_settings(environ={})
    assert settings.google_api_key is None
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.gemini_fallback_models == (
        "gemini-3.5-flash-lite",
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
    )
    assert settings.elevenlabs_api_key is None
    assert settings.elevenlabs_model_id == "eleven_v4"
    assert settings.max_upload_size_mb == 10
    assert settings.help_text_chars == 4000


def test_reads_gemini_settings_and_redacts_key():
    settings = load_settings(
        environ={
            "GOOGLE_API_KEY": "private-google-test-key",
            "NUSKHA_GEMINI_MODEL": "gemini-test-model",
            "NUSKHA_GEMINI_TIMEOUT_SECONDS": "45",
            "NUSKHA_HELP_TEXT_CHARS": "2500",
        }
    )
    assert settings.google_api_key == "private-google-test-key"
    assert settings.gemini_model == "gemini-test-model"
    assert settings.gemini_timeout_seconds == 45
    assert settings.help_text_chars == 2500
    assert "private-google-test-key" not in repr(settings)


def test_reads_tts_key_and_redacts_it():
    settings = load_settings(environ={"ELEVENLABS_API_KEY": "private-test-key"})
    assert settings.elevenlabs_api_key == "private-test-key"
    assert "private-test-key" not in repr(settings)


def test_reads_voice_api_settings_and_redacts_bearer_tokens():
    settings = load_settings(
        environ={
            "NUSKHA_ELEVENLABS_AGENT_ID": "agent-test-id",
            "NUSKHA_ELEVENLABS_WEBHOOK_TOKEN": "private-webhook-token",
            "NUSKHA_VOICE_SESSION_TOKEN": "private-session-token",
        }
    )

    assert settings.elevenlabs_agent_id == "agent-test-id"
    assert settings.elevenlabs_webhook_token == "private-webhook-token"
    assert settings.voice_session_token == "private-session-token"
    assert "private-webhook-token" not in repr(settings)
    assert "private-session-token" not in repr(settings)


def test_voice_api_settings_can_be_read_from_streamlit_secrets():
    settings = load_settings(
        environ={},
        secrets={
            "NUSKHA_ELEVENLABS_AGENT_ID": "agent-from-secrets",
            "NUSKHA_ELEVENLABS_WEBHOOK_TOKEN": "webhook-from-secrets",
            "NUSKHA_VOICE_SESSION_TOKEN": "session-from-secrets",
        },
    )

    assert settings.elevenlabs_agent_id == "agent-from-secrets"
    assert settings.elevenlabs_webhook_token == "webhook-from-secrets"
    assert settings.voice_session_token == "session-from-secrets"
