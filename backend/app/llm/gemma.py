"""Gemma generation through Google AI Studio (T041).

Gemma may call the read-only repository tools declared by the caller (constitution V). Provider failures
become AnswerUnavailable so the API answers 503 answer_unavailable.
"""

import time
from collections.abc import Callable
from typing import Any

from google import genai
from google.genai import errors, types

from app.agent.loop import AnswerUnavailable
from app.config import GEMMA_MODEL
from app.llm.generation import ModelTurn, ToolCall, ToolDecl, TranscriptItem

# Google returns 503 "high demand" and 429 for short spikes. Retry those a few times with a short
# backoff before giving up. Other errors (bad key, bad request) fail at once.
RETRY_DELAYS_S = (3, 8, 15)  # about 26 seconds in total, then the OpenRouter fallback takes over
# 429 is a quota limit, which a few seconds of waiting does not clear, so it is not retried.
RETRYABLE_STATUS = {500, 502, 503, 504}

_SCHEMA_TYPES = {
    "object": "OBJECT",
    "string": "STRING",
    "integer": "INTEGER",
    "number": "NUMBER",
    "boolean": "BOOLEAN",
}


def _schema(node: dict[str, Any]) -> types.Schema:
    props = node.get("properties")
    return types.Schema(
        type=_SCHEMA_TYPES[node["type"]],
        description=node.get("description"),
        properties={k: _schema(v) for k, v in props.items()} if props else None,
        required=node.get("required") or None,
    )


def _to_content(item: TranscriptItem) -> types.Content:
    if isinstance(item, str):
        return types.Content(role="user", parts=[types.Part(text=item)])
    if isinstance(item, ModelTurn):
        if item.raw is not None:
            return item.raw  # the provider's own content, echoed back unchanged
        return types.Content(role="model", parts=[types.Part(text=item.text or "")])
    return types.Content(
        role="user",
        parts=[types.Part.from_function_response(name=r.name, response=r.payload) for r in item],
    )


class GemmaGeneration:
    def __init__(self, api_key: str, model: str = GEMMA_MODEL) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate_turn(
        self, system_rules: str, transcript: list[TranscriptItem], tools: list[ToolDecl]
    ) -> ModelTurn:
        contents = [_to_content(item) for item in transcript]
        config = self._config(system_rules, tools)
        response = self._with_retry(
            lambda: self._client.models.generate_content(
                model=self._model, contents=contents, config=config
            )
        )
        content = response.candidates[0].content if response.candidates else None
        parts = (content.parts or []) if content is not None else []
        calls = tuple(
            ToolCall(name=p.function_call.name, args=dict(p.function_call.args or {}))
            for p in parts
            if p.function_call and p.function_call.name
        )
        text = "".join(p.text for p in parts if p.text and not getattr(p, "thought", False))
        return ModelTurn(text=text or None, tool_calls=calls, raw=content if calls else None)

    @staticmethod
    def _config(system_rules: str, tools: list[ToolDecl]) -> types.GenerateContentConfig:
        if not tools:
            return types.GenerateContentConfig(system_instruction=system_rules)
        declarations = [
            types.FunctionDeclaration(
                name=t.name, description=t.description, parameters=_schema(t.parameters)
            )
            for t in tools
        ]
        return types.GenerateContentConfig(
            system_instruction=system_rules,
            tools=[types.Tool(function_declarations=declarations)],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            ),
            # The app runs the tools itself, through the owner-scoped tool executor.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    @staticmethod
    def _with_retry(call: Callable[[], Any]) -> Any:
        attempt = 0
        while True:
            try:
                return call()
            except Exception as exc:  # noqa: BLE001 - any provider failure is answer_unavailable
                retryable = isinstance(exc, errors.APIError) and exc.code in RETRYABLE_STATUS
                if not retryable or attempt >= len(RETRY_DELAYS_S):
                    raise AnswerUnavailable(type(exc).__name__) from exc
                time.sleep(RETRY_DELAYS_S[attempt])
                attempt += 1
