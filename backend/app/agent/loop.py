"""Bounded tool-calling loop shared by ask and impact (constitution V).

The model may request tools for at most MAX_TOOL_ROUNDS rounds. After that, or when no tools are offered,
it must reply. Each round runs at most MAX_CALLS_PER_ROUND calls; the rest get an error reply, because
the provider expects one reply for every call it made. A reply that does not parse counts as malformed;
MAX_MALFORMED malformed replies raise AnswerUnavailable.
"""

import time
from collections.abc import Callable, Generator
from typing import Any, Protocol

from app.llm.generation import (
    GenerationClient,
    ModelTurn,
    ToolCall,
    ToolDecl,
    ToolReply,
    TranscriptItem,
)

MAX_TOOL_ROUNDS = 2
REQUEST_BUDGET_S = 45.0  # after this, tools are withheld and the model must reply
MAX_CALLS_PER_ROUND = 4
MAX_MALFORMED = 2


class AnswerUnavailable(Exception):
    """Two malformed model replies in a row, or a provider failure. Maps to 503 answer_unavailable."""


class MalformedReply(Exception):
    pass


class ToolExecutor(Protocol):
    def declarations(self) -> list[ToolDecl]: ...

    def call(self, call: ToolCall) -> dict[str, Any]: ...


DEFAULT_CORRECTION = "Your reply could not be read. Reply again in the required format only."


def run_tool_loop[T](
    generation: GenerationClient,
    system_rules: str,
    user_content: str,
    finish: Callable[[str], T],
    tools: ToolExecutor | None = None,
    correction: str = DEFAULT_CORRECTION,
) -> T:
    """Run the model until it replies with text, then return finish(text).

    finish raises MalformedReply when the text does not have the expected shape. After a malformed
    reply, the model sees its own reply followed by `correction`, so the retry is not a replay.
    """
    transcript: list[TranscriptItem] = [user_content]
    declared = tools.declarations() if tools is not None else []
    rounds = 0
    malformed = 0
    started = time.monotonic()
    while True:
        within_budget = time.monotonic() - started < REQUEST_BUDGET_S
        offered = declared if rounds < MAX_TOOL_ROUNDS and within_budget else []
        turn = generation.generate_turn(system_rules, transcript, offered)
        if turn.tool_calls and offered and tools is not None:
            rounds += 1
            transcript.append(turn)
            transcript.append(_run_calls(tools, turn))
            continue
        try:
            return finish(turn.text or "")
        except MalformedReply:
            malformed += 1
            if malformed >= MAX_MALFORMED:
                raise AnswerUnavailable from None
            transcript.append(ModelTurn(text=turn.text or "(no text)"))
            transcript.append(correction)


def stream_tool_loop(
    generation: Any,
    system_rules: str,
    user_content: str,
    tools: ToolExecutor | None = None,
    correction: str = DEFAULT_CORRECTION,
) -> Generator[dict[str, Any], None, str]:
    """Streaming variant of run_tool_loop for a plain-text answer.

    Yields {"type": "text", "text": piece} as the model writes, {"type": "status", "tool": name} when a
    tool round starts, and {"type": "reset"} when text already shown must be discarded (the turn called
    tools, or the reply was empty and is retried). Returns the final answer text. The same round, call,
    and time limits as run_tool_loop apply. Two empty replies in a row raise AnswerUnavailable.
    """
    transcript: list[TranscriptItem] = [user_content]
    declared = tools.declarations() if tools is not None else []
    rounds = 0
    malformed = 0
    started = time.monotonic()
    while True:
        within_budget = time.monotonic() - started < REQUEST_BUDGET_S
        offered = declared if rounds < MAX_TOOL_ROUNDS and within_budget else []
        turn: ModelTurn | None = None
        streamed = False
        for kind, value in generation.stream_turn(system_rules, transcript, offered):
            if kind == "text":
                streamed = True
                yield {"type": "text", "text": value}
            else:
                turn = value
        if turn is None:
            raise AnswerUnavailable("stream_incomplete")
        if turn.tool_calls and offered and tools is not None:
            if streamed:
                yield {"type": "reset"}
            rounds += 1
            for name in dict.fromkeys(call.name for call in turn.tool_calls):
                yield {"type": "status", "tool": name}
            transcript.append(turn)
            transcript.append(_run_calls(tools, turn))
            continue
        text = (turn.text or "").strip()
        if text:
            return text
        malformed += 1
        if malformed >= MAX_MALFORMED:
            raise AnswerUnavailable
        if streamed:
            yield {"type": "reset"}
        transcript.append(ModelTurn(text="(no text)"))
        transcript.append(correction)


def _run_calls(tools: ToolExecutor, turn: ModelTurn) -> list[ToolReply]:
    replies: list[ToolReply] = []
    for position, call in enumerate(turn.tool_calls):
        if position >= MAX_CALLS_PER_ROUND:
            payload: dict[str, Any] = {"error": "call_limit_reached"}
        else:
            payload = tools.call(call)
        replies.append(ToolReply(name=call.name, payload=payload))
    return replies
