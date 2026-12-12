"""Embeddings through OpenRouter's /embeddings endpoint (pay per token).

The model is OPENROUTER_EMBEDDING_MODEL (openai/text-embedding-3-small, requested at 1024 dimensions). Every vector is checked against
EMBEDDING_DIM, so a model with a different size fails the job instead of writing vectors the database
cannot store. Error messages never include the API key.
"""

import time

import httpx

from app.config import EMBEDDING_DIM, OPENROUTER_EMBEDDING_MODEL

API_URL = "https://openrouter.ai/api/v1/embeddings"
BATCH_SIZE = 32
MAX_RETRIES = 4
RETRY_SECONDS = 5
TIMEOUT_SECONDS = 60.0


class EmbeddingFailed(Exception):
    """OpenRouter did not return usable embeddings. The message never includes the key."""


class OpenRouterEmbeddings:
    def __init__(
        self,
        api_key: str,
        model: str = OPENROUTER_EMBEDDING_MODEL,
        http: httpx.Client | None = None,
        sleep=time.sleep,
    ) -> None:
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._sleep = sleep

    def _body(self, texts: list[str]) -> dict:
        body: dict = {"model": self._model, "input": texts}
        if self._model.startswith("openai/text-embedding-3"):
            # OpenAI v3 models return 1536 dimensions unless asked for a smaller size.
            body["dimensions"] = EMBEDDING_DIM
        return body

    def _request(self, texts: list[str]) -> dict:
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self._http.post(
                    API_URL,
                    headers=self._headers,
                    json=self._body(texts),
                )
            except httpx.HTTPError as exc:
                if attempt == MAX_RETRIES:
                    raise EmbeddingFailed("OpenRouter is not reachable.") from exc
                self._sleep(RETRY_SECONDS)
                continue
            if response.status_code == 200:
                return response.json()
            transient = response.status_code == 429 or response.status_code >= 500
            if not transient or attempt == MAX_RETRIES:
                raise EmbeddingFailed(
                    f"OpenRouter embeddings failed (HTTP {response.status_code})."
                )
            self._sleep(RETRY_SECONDS)
        raise EmbeddingFailed("OpenRouter embeddings failed.")

    def _embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        body = self._request(texts)
        items = sorted(body.get("data", []), key=lambda item: item.get("index", 0))
        vectors = [item.get("embedding") for item in items]
        if len(vectors) != len(texts) or any(not isinstance(v, list) for v in vectors):
            raise EmbeddingFailed("OpenRouter returned an unexpected number of embeddings.")
        for vector in vectors:
            if len(vector) != EMBEDDING_DIM:
                raise EmbeddingFailed(
                    f"Model {self._model} returned {len(vector)} dimensions; expected {EMBEDDING_DIM}."
                )
        usage = body.get("usage") or {}
        tokens = int(usage.get("total_tokens") or 0) or sum(len(t) for t in texts) // 4
        return vectors, tokens

    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), BATCH_SIZE):
            batch_vectors, batch_tokens = self._embed(texts[start : start + BATCH_SIZE])
            vectors.extend(batch_vectors)
            tokens += batch_tokens
        return vectors, tokens

    def embed_query(self, text: str) -> list[float]:
        vectors, _ = self._embed([text])
        return vectors[0]
