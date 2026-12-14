"""Gemma through OpenRouter (google/gemma-4-26b-a4b-it). The fallback when Google AI Studio is unavailable.

It speaks the OpenAI-compatible chat API and maps the neutral transcript from app/llm/generation.py.
Repository content sent here leaves Google AI Studio, so the README and constitution say so. Keys and
response bodies are never put in exceptions or logs.
"""

import json
import time
from typing import Any

import httpx

from app.agent.loop import AnswerUnavailable
from app.config import OPENROUTER_GENERATION_MODEL
from app.llm.generation import ModelTurn, ToolCall, ToolDecl, TranscriptItem

URL = "https://openrouter.ai/api/v1/chat/completions"
RETRY_DELAY_S = 3
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def to_messages(system_rules: str, transcript: list[TranscriptItem]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_rules}]
    pending: list[str] = []  # tool_call ids of the last model turn, in call order
    counter = 0
    for item in transcript:
        if isinstance(item, str):
            messages.append({"role": "user", "content": item})
        elif isinstance(item, ModelTurn):
            message: dict[str, Any] = {"role": "assistant", "content": item.text or None}
            pending = []
            if item.tool_calls:
                message["tool_calls"] = []
                for call in item.tool_calls:
                    counter += 1
                    call_id = f"call_{counter}"
                    pending.append(call_id)
                    message["tool_calls"].append(
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": call.name, "arguments": json.dumps(call.args)},
                        }
                    )
            messages.append(message)
        else:
            for reply, call_id in zip(item, pending, strict=True):
                messages.append(
                    {"role": "tool", "tool_call_id": call_id, "content": json.dumps(reply.payload)}
                )
            pending = []
    return messages


def _parse_call(raw: dict[str, Any]) -> ToolCall:
    fn = raw.get("function") or {}
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except (ValueError, TypeError):
        args = {}
    return ToolCall(name=str(fn.get("name", "")), args=args if isinstance(args, dict) else {})


class OpenRouterGeneration:
    def __init__(
        self,
        api_key: str,
        model: str = OPENROUTER_GENERATION_MODEL,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client or httpx.Client(timeout=60)

    def generate_turn(
        self, system_rules: str, transcript: list[TranscriptItem], tools: list[ToolDecl]
    ) -> ModelTurn:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": to_messages(system_rules, transcript),
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
            body["tool_choice"] = "auto"
        message = self._post(body)
        calls = tuple(_parse_call(c) for c in message.get("tool_calls") or [])
        return ModelTurn(text=message.get("content") or None, tool_calls=calls)

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        for attempt in range(2):
            try:
                response = self._client.post(URL, json=body, headers=headers)
            except httpx.HTTPError as exc:
                raise AnswerUnavailable(type(exc).__name__) from None
            if response.status_code == 200:
                try:
                    return response.json()["choices"][0]["message"]
                except (ValueError, KeyError, IndexError, TypeError):
                    raise AnswerUnavailable("openrouter_bad_response") from None
            if response.status_code in RETRYABLE_STATUS and attempt == 0:
                time.sleep(RETRY_DELAY_S)
                continue
            raise AnswerUnavailable(f"openrouter_{response.status_code}")
        raise AnswerUnavailable("openrouter_unavailable")
