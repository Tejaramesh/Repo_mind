"""Scripted fake GenerationClient (T045). Records every call, the tools offered, and counts calls.

A script item is either plain text (a final reply) or a ModelTurn (for example one that requests tools).
"""

from app.llm.generation import ModelTurn, ToolDecl, TranscriptItem


class FakeGenerationClient:
    def __init__(self, responses: list[str | ModelTurn] | None = None) -> None:
        self._responses = list(responses or [])
        self.calls: list[tuple[str, str]] = []  # (system rules, user text of the first turn)
        self.offered: list[list[str]] = []  # tool names offered on each call
        self.transcripts: list[list[TranscriptItem]] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def script(self, *responses: str | ModelTurn) -> None:
        self._responses.extend(responses)

    def generate_turn(
        self, system_rules: str, transcript: list[TranscriptItem], tools: list[ToolDecl]
    ) -> ModelTurn:
        first_user = next(item for item in transcript if isinstance(item, str))
        self.calls.append((system_rules, first_user))
        self.offered.append([t.name for t in tools])
        self.transcripts.append(list(transcript))
        if not self._responses:
            raise RuntimeError("FakeGenerationClient has no scripted response left")
        item = self._responses.pop(0)
        return ModelTurn(text=item) if isinstance(item, str) else item

    def stream_turn(
        self, system_rules: str, transcript: list[TranscriptItem], tools: list[ToolDecl]
    ):
        """Same script as generate_turn, delivered as small text pieces, then the turn (spec 004)."""
        turn = self.generate_turn(system_rules, transcript, tools)
        text = turn.text or ""
        for start in range(0, len(text), 7):
            yield ("text", text[start : start + 7])
        yield ("turn", turn)
