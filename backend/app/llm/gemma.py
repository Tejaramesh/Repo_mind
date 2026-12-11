"""Gemma generation through Google AI Studio (T041). No tools are configured (constitution V).

Provider failures become AnswerUnavailable so the API answers 503 answer_unavailable.
"""

import time

from google import genai
from google.genai import errors, types

from app.config import GENERATION_MODEL
from app.retrieval.answer import AnswerUnavailable

# Google returns 503 "high demand" and 429 for short spikes. Retry those a few times with a short
# backoff before giving up. Other errors (bad key, bad request) fail at once.
RETRY_DELAYS_S = (5, 15)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class GemmaGeneration:
    def __init__(self, api_key: str, model: str = GENERATION_MODEL) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate(self, system_rules: str, user_content: str) -> str:
        config = types.GenerateContentConfig(system_instruction=system_rules)
        attempt = 0
        while True:
            try:
                response = self._client.models.generate_content(
                    model=self._model, contents=user_content, config=config
                )
                return response.text or ""
            except Exception as exc:  # noqa: BLE001 - any provider failure is answer_unavailable
                retryable = isinstance(exc, errors.APIError) and exc.code in RETRYABLE_STATUS
                if not retryable or attempt >= len(RETRY_DELAYS_S):
                    raise AnswerUnavailable(type(exc).__name__) from exc
                time.sleep(RETRY_DELAYS_S[attempt])
                attempt += 1
