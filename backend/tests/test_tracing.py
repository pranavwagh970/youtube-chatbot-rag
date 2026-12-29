import os

from app.config import Settings
from app.tracing import configure_langsmith


def test_langsmith_tracing_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)

    enabled = configure_langsmith(Settings(_env_file=None))

    assert enabled is False


def test_langsmith_flag_without_key_disables_tracing(monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    settings = Settings(_env_file=None, langsmith_tracing=True)

    enabled = configure_langsmith(settings)

    assert enabled is False
    assert os.environ["LANGSMITH_TRACING"] == "false"
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)


def test_langsmith_opt_in_sets_runtime_configuration(monkeypatch):
    settings = Settings(
        _env_file=None,
        langsmith_tracing=True,
        langsmith_api_key="test-key",
        langsmith_project="test-project",
    )

    enabled = configure_langsmith(settings)

    assert enabled is True
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "test-key"
    assert os.environ["LANGSMITH_PROJECT"] == "test-project"
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("LANGSMITH_PROJECT", raising=False)
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
