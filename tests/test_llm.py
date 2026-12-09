"""Provider tests: every way a real call can fail becomes a clear message.

These run the real Anthropic SDK against a pretend network (httpx2.MockTransport):
the SDK builds a real request, and the function below answers instead of the
internet. So the error handling is tested for real, and nothing is ever sent.
"""

import json
import re
from pathlib import Path

import httpx2
import pytest

from backend import llm
from backend.config import REPO_ROOT

REQUEST = {"max_tokens": 500, "effort": "low", "timeout_seconds": 5, "max_retries": 0}
PRETEND_KEY = "pretend-key-for-tests-0000"
SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


def provider_answering(handler) -> llm.AnthropicProvider:
    return llm.AnthropicProvider(
        PRETEND_KEY, "claude-haiku-5-5", REQUEST, transport=httpx2.MockTransport(handler)
    )


def api_error(status: int, kind: str) -> httpx2.Response:
    return httpx2.Response(
        status, json={"type": "error", "error": {"type": kind, "message": "from the test"}}
    )


def test_a_successful_call_returns_text_tokens_and_time():
    def handler(request):
        sent = json.loads(request.content)
        assert sent["model"] == "claude-haiku-5-5"
        assert sent["output_config"]["format"]["type"] == "json_schema"  # we asked for JSON in our shape
        return httpx2.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-5-5",
                "content": [{"type": "text", "text": '{"priority": "low"}'}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 321, "output_tokens": 12},
            },
        )

    reply = provider_answering(handler).complete("system", "user", SCHEMA)
    assert reply.text == '{"priority": "low"}'
    assert (reply.input_tokens, reply.output_tokens) == (321, 12)
    assert reply.model == "claude-haiku-5-5"


def test_a_rejected_key_gives_an_auth_error_that_does_not_show_the_key():
    provider = provider_answering(lambda request: api_error(401, "authentication_error"))
    with pytest.raises(llm.LLMAuthError, match="ANTHROPIC_API_KEY") as caught:
        provider.complete("system", "user", SCHEMA)
    assert PRETEND_KEY not in str(caught.value)


def test_a_rate_limit_gives_a_rate_limit_error():
    provider = provider_answering(lambda request: api_error(429, "rate_limit_error"))
    with pytest.raises(llm.LLMRateLimitError, match="429"):
        provider.complete("system", "user", SCHEMA)


def test_a_timeout_gives_a_timeout_error():
    def handler(request):
        raise httpx2.ReadTimeout("too slow", request=request)

    with pytest.raises(llm.LLMTimeoutError, match="5 seconds"):
        provider_answering(handler).complete("system", "user", SCHEMA)


def test_a_provider_outage_gives_an_unavailable_error():
    provider = provider_answering(lambda request: api_error(529, "overloaded_error"))
    with pytest.raises(llm.LLMUnavailableError, match="529"):
        provider.complete("system", "user", SCHEMA)


def test_an_unknown_model_name_points_at_the_setting():
    provider = provider_answering(lambda request: api_error(404, "not_found_error"))
    with pytest.raises(llm.LLMRequestError, match="TRIAGE_MODEL"):
        provider.complete("system", "user", SCHEMA)


def test_the_fake_provider_can_fail_on_purpose():
    fake = llm.FakeProvider()
    with pytest.raises(llm.LLMTimeoutError):
        fake.complete("system", "Title: x [fake:timeout]", SCHEMA)
    with pytest.raises(llm.LLMRateLimitError):
        fake.complete("system", "Title: x [fake:rate-limit]", SCHEMA)
    assert not fake.complete("system", "Title: x [fake:nonsense]", SCHEMA).text.startswith("{")


def test_only_one_file_in_the_repo_imports_the_sdk():
    importing = [
        path.relative_to(REPO_ROOT).as_posix()
        for folder in ("backend", "evals", "scripts", "tests")
        for path in Path(REPO_ROOT / folder).rglob("*.py")
        if re.search(r"^\s*(import anthropic|from anthropic)", path.read_text(encoding="utf-8"), re.MULTILINE)
    ]
    assert importing == ["backend/llm.py"]
