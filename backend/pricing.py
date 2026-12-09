"""What a model call costs. The numbers live in config/models.toml, not in code."""

import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from backend.config import REPO_ROOT

MODELS_FILE = REPO_ROOT / "config" / "models.toml"


@dataclass(frozen=True)
class ModelPrice:
    model: str
    short_name: str
    input_per_mtok: float
    output_per_mtok: float


@lru_cache
def _load(path: Path = MODELS_FILE) -> dict:
    with path.open("rb") as file:
        return tomllib.load(file)


def load_request_settings() -> dict:
    """max_tokens, effort, timeout_seconds and max_retries: the same for every model."""
    return dict(_load()["request"])


def known_models() -> dict[str, ModelPrice]:
    return {model: ModelPrice(model=model, **values) for model, values in _load()["models"].items()}


def resolve_model(name: str) -> str:
    """Accept a full model ID or a short name ("haiku") and return the full ID."""
    models = known_models()
    if name in models:
        return name
    for model, price in models.items():
        if price.short_name == name:
            return model
    raise ValueError(f"Unknown model {name!r}. config/models.toml lists: {', '.join(models)}")


def price_for(model: str) -> ModelPrice:
    try:
        return known_models()[model]
    except KeyError:
        raise ValueError(
            f"No price for model {model!r}. Add it to config/models.toml, or set TRIAGE_MODEL "
            f"to one of: {', '.join(known_models())}"
        ) from None


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = price_for(model)
    return (input_tokens * price.input_per_mtok + output_tokens * price.output_per_mtok) / 1_000_000
