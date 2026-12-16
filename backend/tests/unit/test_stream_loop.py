"""Streaming tool loop (spec 004): text events, status per tool round, reset, and malformed replies."""

import pytest

from app.agent.loop import AnswerUnavailable, stream_tool_loop
from app.llm.generation import ModelTurn, ToolCall, ToolDecl
from tests.fakes.generation import FakeGenerationClient


class _Tools:
    def declarations(self):
        return [ToolDecl(name="search_code", description="d", parameters={"type": "object"})]

    def call(self, call):
        return {"result": "ok"}


def _run(gen, tools=None):
    events = []
    iterator = stream_tool_loop(gen, "rules", "question", tools=tools)
    try:
        while True:
            events.append(next(iterator))
    except StopIteration as stop:
        return events, stop.value


def test_plain_answer_streams_text_and_returns_it() -> None:
    events, answer = _run(FakeGenerationClient(["Plain answer [3]."]))
    assert answer == "Plain answer [3]."
    assert "".join(e["text"] for e in events if e["type"] == "text") == "Plain answer [3]."
    assert not any(e["type"] == "reset" for e in events)


def test_tool_round_resets_partial_text_and_reports_status() -> None:
    turn = ModelTurn(text="partial", tool_calls=(ToolCall("search_code", {"query": "q"}),))
    events, answer = _run(FakeGenerationClient([turn, "Final [1]."]), tools=_Tools())
    kinds = [e["type"] for e in events]
    assert kinds.index("reset") < kinds.index("status")
    assert {"type": "status", "tool": "search_code"} in events
    assert answer == "Final [1]."


def test_two_empty_replies_raise_unavailable() -> None:
    with pytest.raises(AnswerUnavailable):
        _run(FakeGenerationClient(["", ""]))
