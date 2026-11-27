"""ADK Web entry point."""

from nuskha_samjho.agent import create_agent
from nuskha_samjho.config import load_settings


root_agent = create_agent(load_settings().gemini_model)
