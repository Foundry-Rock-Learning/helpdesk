"""Triage tests: the prompt, the parsing of a model's reply, and the cost log.

Everything here uses the fake provider or a hand-written reply. No network, no key.
"""

import logging

import pytest

from backend import pricing, triage
from backend.llm import FakeProvider, LLMReply
from backend.models import Category, Priority


def reply(text: str, stop_reason: str = "end_turn") -> LLMReply:
    return LLMReply(text=text, model="fake-keyword-rules", input_tokens=10, output_tokens=5, seconds=0.0,
                    stop_reason=stop_reason)  # fmt: skip


def test_a_good_reply_becomes_a_suggestion():
    text = '{"priority": "high", "category": "network", "summary": "VPN is down for one person."}'
    suggestion = triage.parse_reply(reply(text))
    assert suggestion.priority is Priority.high
    assert suggestion.category is Category.network


def test_a_reply_that_is_not_json_is_refused_with_a_clear_message():
    with pytest.raises(triage.BadReplyError, match="not valid JSON"):
        triage.parse_reply(reply("Sure! This one sounds urgent."))


def test_json_of_the_wrong_shape_is_refused_and_says_which_field():
    with pytest.raises(triage.BadReplyError, match="priority"):
        triage.parse_reply(reply('{"priority": "catastrophic", "category": "network", "summary": "x"}'))


def test_a_reply_that_was_cut_off_says_so():
    with pytest.raises(triage.BadReplyError, match="max_tokens"):
        triage.parse_reply(reply('{"priority": "hi', stop_reason="max_tokens"))


def test_the_ticket_is_wrapped_in_tags_and_the_prompt_comes_from_the_file():
    message = triage.build_user_message("Laptop will not start", "Black screen")
    assert message.startswith("<ticket>") and message.endswith("</ticket>")
    assert "Title: Laptop will not start" in message
    assert "<ticket>" in triage.load_prompt()  # the prompt tells the model what the tags mean


def test_the_fake_provider_gives_a_checked_suggestion_for_free():
    result = triage.suggest(FakeProvider(), "Cannot log in", "My password expired and I am locked out")
    assert result.suggestion.category is Category.access
    assert result.suggestion.priority is Priority.high
    assert result.cost_usd == 0


def test_every_model_call_logs_its_tokens_and_cost(caplog):
    with caplog.at_level(logging.INFO, logger="backend.triage"):
        triage.suggest(FakeProvider(), "Request a second monitor", "No rush")
    line = caplog.text
    assert "model=fake-keyword-rules" in line
    assert "input_tokens=" in line and "output_tokens=" in line and "cost_usd=0.000000" in line


def test_cost_is_tokens_times_the_price_in_the_config_file():
    # 1,000,000 tokens in and 1,000,000 out, at the prices in config/models.toml
    price = pricing.price_for("claude-haiku-5-5")
    expected = price.input_per_mtok + price.output_per_mtok
    assert pricing.cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(expected)


def test_a_model_with_no_price_is_an_error_not_a_free_call():
    with pytest.raises(ValueError, match="config/models.toml"):
        pricing.cost_usd("claude-made-up-9", 100, 100)


def test_short_names_resolve_to_full_model_ids():
    assert pricing.resolve_model("haiku") == "claude-haiku-5-5"
    assert pricing.resolve_model("claude-opus-5-5") == "claude-opus-5-5"
