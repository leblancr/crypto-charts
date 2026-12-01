import importlib

import pytest


def test_shared_config_loads_groq_settings(monkeypatch):
    settings = {
        "DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
        "JWT_SECRET": "test-secret",
        "LLM_PROVIDER": "groq",
        "GROQ_API_KEY": "test-api-key",
        "GROQ_MODEL": "openai/gpt-oss-120b",
    }

    for key, value in settings.items():
        monkeypatch.setenv(key, value)

    import backend.config as config
    importlib.reload(config)

    assert config.DATABASE_URL == settings["DATABASE_URL"]
    assert config.JWT_SECRET == settings["JWT_SECRET"]
    assert config.LLM_PROVIDER == "groq"
    assert config.GROQ_API_KEY == "test-api-key"
    assert config.GROQ_MODEL == "openai/gpt-oss-120b"


def test_assistant_uses_shared_config(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://test:test@localhost/test",
    )
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-api-key")

    import backend.config as config
    importlib.reload(config)

    import backend.assistant.agent as agent
    importlib.reload(agent)

    assert agent.PROVIDER == config.LLM_PROVIDER
    assert agent.GROQ_API_KEY == config.GROQ_API_KEY


def test_invalid_provider_is_rejected(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://test:test@localhost/test",
    )
    monkeypatch.setenv("LLM_PROVIDER", "invalid")

    import backend.config as config

    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        importlib.reload(config)
