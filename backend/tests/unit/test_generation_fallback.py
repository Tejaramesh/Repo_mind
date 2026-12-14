"""Fallback from Google AI Studio to Gemma on OpenRouter (constitution V, generation). No network."""

import json

import httpx
import pytest

from app.agent.loop import AnswerUnavailable
from app.llm.fallback import WithFallback, with_fallback
from app.llm.generation import ModelTurn, ToolCall, ToolReply
from app.llm.openrouter_generation import OpenRouterGeneration, to_messages
from tests.fakes.generation import FakeGenerationClient


class Busy:
    """A primary that is always unavailable, and counts how often it was asked."""

    def __init__(self) -> None:
        self.calls = 0

    def generate_turn(self, system_rules, transcript, tools):
        self.calls += 1
        raise AnswerUnavailable("503")


def test_primary_failure_moves_the_request_to_fallback_and_it_stays_there() -> None:
    primary = Busy()
    fallback = FakeGenerationClient(["first", "second"])
    generation = WithFallback(primary, fallback)

    assert generation.generate_turn("sys", ["q"], []).text == "first"
    assert generation.generate_turn("sys", ["q", "more"], []).text == "second"
    assert primary.calls == 1


def test_no_fallback_configured_returns_the_primary_unchanged() -> None:
    primary = FakeGenerationClient()
    assert with_fallback(primary, None) is primary


def test_both_providers_unavailable_raises() -> None:
    generation = WithFallback(Busy(), Busy())
    with pytest.raises(AnswerUnavailable):
        generation.generate_turn("sys", ["q"], [])


def test_transcript_maps_tool_calls_and_replies_to_matching_ids() -> None:
    transcript = [
        "question",
        ModelTurn(text=None, tool_calls=(ToolCall("search_code", {"query": "x"}),), raw="g"),
        [ToolReply("search_code", {"result": "passages"})],
        "correction",
    ]
    messages = to_messages("sys", transcript)
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "tool", "user"]
    call = messages[2]["tool_calls"][0]
    assert json.loads(call["function"]["arguments"]) == {"query": "x"}
    assert messages[3]["tool_call_id"] == call["id"]
    assert json.loads(messages[3]["content"]) == {"result": "passages"}


def test_openrouter_parses_tool_calls_and_sends_tools() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        message = {
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": '{"file_path": "a.py"}'},
                }
            ],
        }
        return httpx.Response(200, json={"choices": [{"message": message}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    gen = OpenRouterGeneration("sk-test-key", client=client)
    from app.agent.tools import DECLARATIONS

    turn = gen.generate_turn("sys", ["q"], list(DECLARATIONS))
    assert turn.tool_calls == (ToolCall("read_file", {"file_path": "a.py"}),)
    assert seen["auth"] == "Bearer sk-test-key"
    from app.config import OPENROUTER_GENERATION_MODEL
    assert seen["body"]["model"] == OPENROUTER_GENERATION_MODEL
    assert [t["function"]["name"] for t in seen["body"]["tools"]] == [d.name for d in DECLARATIONS]


def test_openrouter_retries_once_on_overload_then_fails_without_leaking_the_key(
    monkeypatch,
) -> None:
    from app.llm import openrouter_generation

    monkeypatch.setattr(openrouter_generation.time, "sleep", lambda _s: None)
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(503, json={"error": "busy sk-test-key"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    gen = OpenRouterGeneration("sk-test-key", client=client)
    with pytest.raises(AnswerUnavailable) as info:
        gen.generate_turn("sys", ["q"], [])
    assert attempts["n"] == 2
    assert "sk-test-key" not in str(info.value)
