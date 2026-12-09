"""Config tests: settings come from a .env file, and real environment variables win."""

import pytest

from backend.config import REPO_ROOT, load_settings

KEYS = [
    "APP_ENV", "APP_PORT", "DATABASE_PATH", "FRONTEND_ORIGINS", "LOG_LEVEL", "ADMIN_API_KEY",
    "LLM_PROVIDER", "TRIAGE_MODEL", "ANTHROPIC_API_KEY",
]  # fmt: skip


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)


def write_env(tmp_path, *lines: str):
    env_file = tmp_path / ".env"
    env_file.write_text("\n".join(lines) + "\n")
    return env_file


def test_missing_admin_key_stops_the_app_with_a_clear_message(tmp_path):
    with pytest.raises(RuntimeError, match="ADMIN_API_KEY is not set"):
        load_settings(tmp_path / "no-such-file.env")


def test_values_are_read_from_the_env_file(tmp_path):
    env_file = write_env(
        tmp_path, "ADMIN_API_KEY=abc", "APP_PORT=9000", "FRONTEND_ORIGINS=http://a.test, http://b.test"
    )
    settings = load_settings(env_file)
    assert settings.port == 9000
    assert settings.frontend_origins == ["http://a.test", "http://b.test"]
    assert settings.database_path == REPO_ROOT / "data" / "helpdesk.db"  # the default


def test_a_real_environment_variable_beats_the_env_file(tmp_path, monkeypatch):
    env_file = write_env(tmp_path, "ADMIN_API_KEY=abc", "APP_PORT=9000")
    monkeypatch.setenv("APP_PORT", "9100")
    assert load_settings(env_file).port == 9100


def test_the_default_provider_is_the_fake_one_and_needs_no_key(tmp_path):
    assert load_settings(write_env(tmp_path, "ADMIN_API_KEY=abc")).llm_provider == "fake"


def test_the_real_provider_without_a_key_stops_the_app_with_a_clear_message(tmp_path):
    env_file = write_env(tmp_path, "ADMIN_API_KEY=abc", "LLM_PROVIDER=anthropic", "ANTHROPIC_API_KEY=")
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY is not set"):
        load_settings(env_file)


def test_an_unknown_provider_is_refused(tmp_path):
    with pytest.raises(RuntimeError, match="must be one of"):
        load_settings(write_env(tmp_path, "ADMIN_API_KEY=abc", "LLM_PROVIDER=openai"))


def test_printing_the_settings_never_shows_a_secret(tmp_path):
    env_file = write_env(
        tmp_path, "ADMIN_API_KEY=admin-secret", "LLM_PROVIDER=anthropic", "ANTHROPIC_API_KEY=model-secret"
    )
    shown = repr(load_settings(env_file))
    assert "admin-secret" not in shown and "model-secret" not in shown
    assert "llm_provider='anthropic'" in shown
