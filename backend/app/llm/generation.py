"""Generation client interface (T041).

The model may request read-only repository tools (constitution V). The server declares the tools, runs
them against the owner's index, and returns the results as data. The model never receives a
credential or an identifier it can change.
"""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolDecl:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON-schema object: type, properties, required


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ToolReply:
    name: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class ModelTurn:
    text: str | None
    tool_calls: tuple[ToolCall, ...] = ()
    # Provider content for a turn that requested tools. It is sent back unchanged on the next call.
    raw: Any = None


# One conversation step: the user's text, a model turn, or the results of the tools it asked for.
TranscriptItem = str | ModelTurn | list[ToolReply]


class GenerationClient(Protocol):
    def generate_turn(
        self, system_rules: str, transcript: list[TranscriptItem], tools: list[ToolDecl]
    ) -> ModelTurn:
        """Return the model's next turn. An empty tools list means the model cannot call tools."""
        ...
