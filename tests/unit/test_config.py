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


def test_reads_gemini_settings_and_redacts_key():
    settings = load_settings(
        environ={
            "GOOGLE_API_KEY": "private-google-test-key",
            "NUSKHA_GEMINI_MODEL": "gemini-test-model",
            "NUSKHA_GEMINI_TIMEOUT_SECONDS": "45",
        }
    )
    assert settings.google_api_key == "private-google-test-key"
    assert settings.gemini_model == "gemini-test-model"
    assert settings.gemini_timeout_seconds == 45
    assert "private-google-test-key" not in repr(settings)


def test_reads_tts_key_and_redacts_it():
    settings = load_settings(environ={"ELEVENLABS_API_KEY": "private-test-key"})
    assert settings.elevenlabs_api_key == "private-test-key"
    assert "private-test-key" not in repr(settings)
