"""The model provider: the ONLY file in this repo that imports the Anthropic SDK.

Everything else asks a "provider" for a reply and gets back plain Python: the text,
the token counts and how long it took. That buys three things:

- swapping the provider (or the SDK version) means editing this one file;
- tests and CI use FakeProvider, so they are free, offline and never need a key;
- every way a call can fail is turned into one of the LLMError classes below,
  each with a message a person can act on. None of them ever contains the key.
"""

import json
import time
from dataclasses import dataclass
from typing import Protocol

import anthropic

from backend import pricing
from backend.config import Settings


class LLMError(Exception):
    """Something went wrong getting a usable answer from the model."""


class LLMAuthError(LLMError):
    """The provider rejected our key."""


class LLMTimeoutError(LLMError):
    """The provider took too long."""


class LLMRateLimitError(LLMError):
    """We sent too many requests, or ran out of quota."""


class LLMUnavailableError(LLMError):
    """We could not reach the provider, or it had a problem of its own."""


class LLMRequestError(LLMError):
    """The provider understood us and said no: a wrong model name, a bad request."""


@dataclass(frozen=True)
class LLMReply:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    seconds: float
    stop_reason: str = "end_turn"  # "max_tokens" = cut off; "refusal" = the model declined


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, user: str, schema: dict) -> LLMReply: ...


def _timeout_message(seconds: float) -> str:
    return (
        f"The model did not answer within {seconds:g} seconds. Try again; if it keeps happening, "
        "raise timeout_seconds in config/models.toml."
    )


RATE_LIMIT_MESSAGE = (
    "The model provider is rate-limiting us (HTTP 429): too many requests, or the account is out of "
    "credit. Wait a minute and try again, and check the usage page in the Claude Console."
)


class AnthropicProvider:
    """Calls a real Claude model. Costs money on every call."""

    name = "anthropic"

    def __init__(self, api_key: str, model: str, request: dict, transport=None) -> None:
        self.model = model
        self._max_tokens = request["max_tokens"]
        self._effort = request["effort"]
        self._timeout = request["timeout_seconds"]
        # "transport" exists for tests: they hand in a pretend network, so no test can spend money.
        http_client = anthropic.DefaultHttpxClient(transport=transport) if transport else None
        self._client = anthropic.Anthropic(
            api_key=api_key,
            timeout=self._timeout,
            max_retries=request["max_retries"],
            http_client=http_client,
        )

    def complete(self, system: str, user: str, schema: dict) -> LLMReply:
        started = time.perf_counter()
        try:
            message = self._client.messages.create(
                model=self.model,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                # "format" makes the API hold the reply to our JSON schema.
                output_config={"effort": self._effort, "format": {"type": "json_schema", "schema": schema}},
            )
        # Most specific first. APITimeoutError is a kind of APIConnectionError, so it goes above it.
        except anthropic.APITimeoutError as error:
            raise LLMTimeoutError(_timeout_message(self._timeout)) from error
        except anthropic.APIConnectionError as error:
            raise LLMUnavailableError(
                "Could not reach api.anthropic.com. Check your internet connection and any company proxy."
            ) from error
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise LLMAuthError(
                f"Anthropic rejected the API key (HTTP {error.status_code}). Check ANTHROPIC_API_KEY "
                "in .env: it may be mistyped, revoked, or not allowed to use this model."
            ) from error
        except anthropic.NotFoundError as error:
            raise LLMRequestError(
                f"Anthropic does not know the model {self.model!r} (HTTP 404). "
                "Check TRIAGE_MODEL against config/models.toml."
            ) from error
        except anthropic.RateLimitError as error:
            raise LLMRateLimitError(RATE_LIMIT_MESSAGE) from error
        except anthropic.APIStatusError as error:
            if error.status_code >= 500:
                raise LLMUnavailableError(
                    f"Anthropic had a problem of its own (HTTP {error.status_code}). Try again in a minute."
                ) from error
            raise LLMRequestError(
                f"Anthropic rejected the request (HTTP {error.status_code}): {error.message}"
            ) from error

        return LLMReply(
            text="".join(block.text for block in message.content if block.type == "text"),
            model=message.model,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,  # includes the model's thinking: it is billed too
            seconds=time.perf_counter() - started,
            stop_reason=message.stop_reason or "end_turn",
        )


# --- The fake provider -----------------------------------------------------------

CATEGORY_KEYWORDS = {
    "security": ["phishing", "suspicious", "malware", "virus", "ransom", "stolen", "lost my"],
    "access": ["password", "log in", "login", "locked out", "access", "permission", "account"],
    "network": ["wi-fi", "wifi", "vpn", "internet", "network", "connection"],
    "hardware": ["laptop", "monitor", "printer", "keyboard", "mouse", "screen", "headset", "battery"],
    "software": ["install", "licence", "license", "crash", "excel", "outlook", "teams", "update"],
}
HIGH_WORDS = ["cannot", "can't", "unable", "nobody", "everyone", "whole", "urgent", "locked out", "stolen"]
LOW_WORDS = ["request", "please", "would like", "how do i", "no rush", "when you have time", "new starter"]


class FakeProvider:
    """Stands in for a model: keyword rules, no network, no key, no cost.

    It is deliberately not clever, which makes it a useful baseline in evals/.
    Three magic phrases in a ticket make it fail on purpose, so every failure can
    be seen (and tested) without a real provider:
        [fake:nonsense]    a reply that is not JSON
        [fake:timeout]     the provider took too long
        [fake:rate-limit]  the provider said "slow down"
    """

    name = "fake"
    model = "fake-keyword-rules"

    def complete(self, system: str, user: str, schema: dict) -> LLMReply:
        started = time.perf_counter()
        text = user.lower()
        if "[fake:timeout]" in text:
            raise LLMTimeoutError(_timeout_message(pricing.load_request_settings()["timeout_seconds"]))
        if "[fake:rate-limit]" in text:
            raise LLMRateLimitError(RATE_LIMIT_MESSAGE)
        if "[fake:nonsense]" in text:
            reply = "Sure! This one sounds fairly urgent to me, probably hardware?"
        else:
            title = next((line[7:] for line in user.splitlines() if line.startswith("Title: ")), "A ticket")
            category = next(
                (name for name, words in CATEGORY_KEYWORDS.items() if any(w in text for w in words)), "other"
            )
            if any(word in text for word in HIGH_WORDS) or category == "security":
                priority = "high"
            elif any(word in text for word in LOW_WORDS):
                priority = "low"
            else:
                priority = "medium"
            reply = json.dumps({"priority": priority, "category": category, "summary": title.strip()[:200]})
        return LLMReply(
            text=reply,
            model=self.model,
            input_tokens=(len(system) + len(user)) // 4,  # a rough guess: about four characters a token
            output_tokens=len(reply) // 4,
            seconds=time.perf_counter() - started,
        )


def make_provider(settings: Settings) -> Provider:
    """Build the provider this machine's settings ask for (LLM_PROVIDER, TRIAGE_MODEL)."""
    if settings.llm_provider == "fake":
        return FakeProvider()
    return provider_for_model(settings, settings.triage_model)


def provider_for_model(settings: Settings, model: str) -> Provider:
    """Build a provider for one named model. evals/ uses this to compare several."""
    if model == FakeProvider.model:
        return FakeProvider()
    pricing.price_for(model)  # fail now, with a clear message, if we could not cost this model
    if not settings.anthropic_api_key:
        raise LLMAuthError(
            f"{model} is a real model and needs ANTHROPIC_API_KEY, which is not set. "
            "Put your key in .env (README, 'Using a real model')."
        )
    return AnthropicProvider(settings.anthropic_api_key, model, pricing.load_request_settings())
