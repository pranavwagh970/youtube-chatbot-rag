"""Opt-in LangSmith environment configuration."""

import os

from app.config import Settings


def configure_langsmith(settings: Settings) -> bool:
    """Enable LangSmith only when both the flag and a key are configured."""
    if not settings.langsmith_tracing:
        return False
    if not settings.langsmith_api_key:
        os.environ["LANGSMITH_TRACING"] = "false"
        return False

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    if settings.langsmith_endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    return True
