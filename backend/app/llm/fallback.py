"""Per-request fallback from Google AI Studio to OpenRouter (constitution V, generation).

A request that moves to the fallback stays on it. Its transcript then holds only neutral turns, so the
Google-specific content echoed on earlier turns is never sent to the other provider.
"""

from typing import Any

from app.agent.loop import AnswerUnavailable
from app.llm.generation import ModelTurn, ToolDecl, TranscriptItem


class WithFallback:
    def __init__(self, primary: Any, fallback: Any) -> None:
        self._primary = primary
        self._fallback = fallback
        self._active = primary

    def generate_turn(
        self, system_rules: str, transcript: list[TranscriptItem], tools: list[ToolDecl]
    ) -> ModelTurn:
        try:
            return self._active.generate_turn(system_rules, transcript, tools)
        except AnswerUnavailable:
            if self._active is self._fallback:
                raise
            self._active = self._fallback
            return self._active.generate_turn(system_rules, transcript, tools)


def with_fallback(primary: Any, fallback: Any) -> Any:
    return primary if fallback is None else WithFallback(primary, fallback)
