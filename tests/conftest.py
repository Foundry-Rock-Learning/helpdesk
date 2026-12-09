"""Shared test setup. Each test gets its own throwaway database, so tests never
touch data/helpdesk.db and never depend on your .env file.

Tests also never call a real model. The settings below say LLM_PROVIDER=fake, and
the first fixture removes any real key from the environment before every test,
so even a mistake in a test cannot spend money.
"""

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings


@pytest.fixture(autouse=True)
def no_real_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        app_env="test",
        port=8000,
        database_path=tmp_path / "test.db",
        frontend_origins=["http://localhost:5173"],
        log_level="WARNING",
        admin_api_key="test-key",
        llm_provider="fake",
    )


@pytest.fixture
def client(settings) -> TestClient:
    return TestClient(create_app(settings))
