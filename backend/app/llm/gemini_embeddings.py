"""Embeddings through the Gemini API free tier (gemini-embedding-001), 1024 dimensions.

Uses the same GEMINI_API_KEY as generation. output_dimensionality keeps the vector size that the
database schema already uses (vector(1024)).
"""

import time

from google import genai
from google.genai import types
from google.genai.errors import ClientError, ServerError

from app.config import EMBEDDING_DIM, GEMINI_EMBEDDING_MODEL

BATCH_SIZE = 10  # free tier counts every text toward the per-minute request limit
MAX_RETRIES = 6
RETRY_SECONDS = 45
TIMEOUT_MS = 60_000  # the free-tier per-minute window resets within about a minute


class GeminiEmbeddings:
    def __init__(self, api_key: str, model: str = GEMINI_EMBEDDING_MODEL) -> None:
        # A request timeout stops a hung connection from stalling the worker forever.
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS)
        )
        self._model = model

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBEDDING_DIM)
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self._client.models.embed_content(
                    model=self._model, contents=texts, config=config
                )
                return [list(e.values) for e in response.embeddings]
            except Exception as exc:  # noqa: BLE001 - retry only transient failures
                transient = isinstance(exc, ServerError) or (
                    isinstance(exc, ClientError) and exc.code == 429
                )
                if not transient and not _is_timeout(exc):
                    raise
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_SECONDS)
        raise RuntimeError("unreachable")

    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors.extend(self._embed(texts[start : start + BATCH_SIZE], "RETRIEVAL_DOCUMENT"))
        # The free API does not report token counts. Estimate about 4 characters per token,
        # which is recorded as embedding_tokens for usage logging (FR-045).
        tokens = sum(len(t) for t in texts) // 4
        return vectors, tokens

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


def _is_timeout(exc: Exception) -> bool:
    return "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower()
