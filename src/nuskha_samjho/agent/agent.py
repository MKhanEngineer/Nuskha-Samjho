"""ADK Web entry point for the existing prescription-reading agent."""

from nuskha_samjho.agent import create_agent
from nuskha_samjho.config import load_settings


# ADK loads the project's .env before importing this module. The factory is
# the only place where agent instructions and structured output are defined.
root_agent = create_agent(load_settings().gemini_model)
