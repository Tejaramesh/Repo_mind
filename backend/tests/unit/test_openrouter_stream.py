"""OpenRouter streamed replies (spec 004): text pieces and tool-call pieces are assembled correctly."""

import json

from app.llm.openrouter_generation import OpenRouterGeneration


class _Response:
    status_code = 200

    def __init__(self, lines):
        self._lines = lines

    def iter_lines(self):
        return iter(self._lines)


class _Context:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self._response

    def __exit__(self, *exc):
        return False


class _Client:
    def __init__(self, lines):
        self._lines = lines

    def stream(self, *args, **kwargs):
        return _Context(_Response(self._lines))


def _frame(delta):
    return "data: " + json.dumps({"choices": [{"delta": delta}]})


def test_text_and_split_tool_call_are_assembled() -> None:
    lines = [
        _frame({"content": "Hel"}),
        _frame({"content": "lo [3]"}),
        _frame(
            {
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "c1",
                        "function": {"name": "search_", "arguments": '{"query":'},
                    }
                ]
            }
        ),
        _frame({"tool_calls": [{"index": 0, "function": {"name": "code", "arguments": ' "q"}'}}]}),
        "data: [DONE]",
    ]
    gen = OpenRouterGeneration("key", client=_Client(lines))
    pieces = list(gen.stream_turn("rules", ["question"], []))
    texts = [value for kind, value in pieces if kind == "text"]
    kind, turn = pieces[-1]
    assert kind == "turn"
    assert "".join(texts) == "Hello [3]" == turn.text
    assert [(c.name, c.args) for c in turn.tool_calls] == [("search_code", {"query": "q"})]
