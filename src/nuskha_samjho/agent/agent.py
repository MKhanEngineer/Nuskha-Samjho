"""ADK Web entry point."""

from nuskha_samjho.agent import create_agent, create_general_agent
from nuskha_samjho.config import load_settings


settings = load_settings()
root_agent = create_general_agent(
    settings.gemini_model,
    settings.gemini_fallback_models,
    prescription_reader=create_agent(settings.gemini_model, settings.gemini_fallback_models),
)
