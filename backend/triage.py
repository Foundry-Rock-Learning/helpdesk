"""AI triage: one ticket in, one checked suggestion out.

The path of a single request:
    ticket  ->  prompt (prompts/triage.md + the ticket)  ->  model  ->  reply text
            ->  parsed and validated Suggestion, or a BadReplyError that says why not

A model's reply is input from outside, like a form a stranger filled in. This file
never trusts it: it is parsed, checked against models.Suggestion, and only then used.
"""

import hashlib
import json
import logging
from dataclasses import dataclass

from pydantic import ValidationError

from backend import pricing
from backend.config import REPO_ROOT
from backend.llm import LLMError, LLMReply, Provider
from backend.models import Category, Priority, Suggestion

logger = logging.getLogger(__name__)

PROMPT_FILE = REPO_ROOT / "prompts" / "triage.md"

# The shape we ask the model for. Built from the same enums the rest of the app uses,
# so adding a category in models.py changes what the model is allowed to answer.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "priority": {"type": "string", "enum": [p.value for p in Priority]},
        "category": {"type": "string", "enum": [c.value for c in Category]},
        "summary": {"type": "string"},
    },
    "required": ["priority", "category", "summary"],
    "additionalProperties": False,
}


class BadReplyError(LLMError):
    """The model answered, but not with something we can use."""


@dataclass(frozen=True)
class TriageResult:
    suggestion: Suggestion
    reply: LLMReply
    cost_usd: float


def load_prompt() -> str:
    return PROMPT_FILE.read_text(encoding="utf-8")


def prompt_version() -> str:
    """A short fingerprint of the prompt file, so results can say which prompt produced them."""
    return hashlib.sha256(PROMPT_FILE.read_bytes()).hexdigest()[:8]


def build_user_message(title: str, description: str) -> str:
    return f"<ticket>\nTitle: {title}\nDescription: {description or '(none given)'}\n</ticket>"


def parse_reply(reply: LLMReply) -> Suggestion:
    if reply.stop_reason == "max_tokens":
        raise BadReplyError(
            "The model's reply was cut off before it finished (it hit max_tokens). "
            "Raise max_tokens in config/models.toml."
        )
    if reply.stop_reason == "refusal":
        raise BadReplyError("The model declined to answer this ticket. Triage it by hand.")
    try:
        data = json.loads(reply.text)
    except json.JSONDecodeError:
        raise BadReplyError(f"The model's reply was not valid JSON. It began: {reply.text[:60]!r}") from None
    try:
        return Suggestion.model_validate(data)
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['msg']}" for e in error.errors())
        raise BadReplyError(
            f"The model's reply was JSON but not the shape we asked for ({problems})"
        ) from None


def suggest(provider: Provider, title: str, description: str = "") -> TriageResult:
    """Ask the model about one ticket. Raises LLMError (see backend/llm.py) if it cannot."""
    reply = provider.complete(load_prompt(), build_user_message(title, description), REPLY_SCHEMA)
    cost = pricing.cost_usd(reply.model, reply.input_tokens, reply.output_tokens)
    # Logged before parsing: a reply we cannot use was still paid for.
    logger.info(
        "Model call: provider=%s model=%s input_tokens=%s output_tokens=%s cost_usd=%.6f seconds=%.2f",
        provider.name,
        reply.model,
        reply.input_tokens,
        reply.output_tokens,
        cost,
        reply.seconds,
    )
    return TriageResult(suggestion=parse_reply(reply), reply=reply, cost_usd=cost)
