"""Settings: every value that differs between machines comes from the environment.

Order of precedence: real environment variables first, then the .env file,
then the defaults below. The secrets (ADMIN_API_KEY, ANTHROPIC_API_KEY) have no
default on purpose, and are kept out of anything that prints a Settings object.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_FILE = REPO_ROOT / "data" / "seed_tickets.json"

LLM_PROVIDERS = ("fake", "anthropic")


@dataclass(frozen=True)
class Settings:
    app_env: str
    port: int
    database_path: Path
    frontend_origins: list[str]
    log_level: str
    admin_api_key: str = field(repr=False)  # repr=False: print(settings) and log lines never show it
    llm_provider: str = "fake"
    triage_model: str = "claude-opus-5-5"
    anthropic_api_key: str = field(default="", repr=False)


def load_settings(env_file: Path = REPO_ROOT / ".env") -> Settings:
    # A missing .env file is fine here: dotenv_values() just returns nothing.
    values = {**dotenv_values(env_file), **os.environ}

    admin_api_key = values.get("ADMIN_API_KEY") or ""
    if not admin_api_key:
        raise RuntimeError("ADMIN_API_KEY is not set. Copy .env.example to .env (README, step 2).")

    llm_provider = (values.get("LLM_PROVIDER") or "fake").strip().lower()
    if llm_provider not in LLM_PROVIDERS:
        raise RuntimeError(
            f"LLM_PROVIDER is {llm_provider!r}. It must be one of: {', '.join(LLM_PROVIDERS)}."
        )

    anthropic_api_key = (values.get("ANTHROPIC_API_KEY") or "").strip()
    if llm_provider == "anthropic" and not anthropic_api_key:
        raise RuntimeError(
            "LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set. Put your key in .env "
            "(README, 'Using a real model'), or set LLM_PROVIDER=fake to run without one."
        )

    database_path = Path(values.get("DATABASE_PATH") or "data/helpdesk.db")
    if not database_path.is_absolute():
        database_path = REPO_ROOT / database_path

    origins = values.get("FRONTEND_ORIGINS") or "http://localhost:5173"
    return Settings(
        app_env=values.get("APP_ENV") or "dev",
        port=int(values.get("APP_PORT") or 8000),
        database_path=database_path,
        frontend_origins=[o.strip() for o in origins.split(",") if o.strip()],
        log_level=(values.get("LOG_LEVEL") or "INFO").upper(),
        admin_api_key=admin_api_key,
        llm_provider=llm_provider,
        triage_model=(values.get("TRIAGE_MODEL") or "claude-opus-5-5").strip(),
        anthropic_api_key=anthropic_api_key,
    )
