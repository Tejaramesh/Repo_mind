"""Voyage embedding client (T040, spike S6 passed: 1024 dimensions, batches of 64 accepted)."""

import voyageai

from app.config import EMBEDDING_MODEL

BATCH_SIZE = 64


class VoyageEmbeddings:
    def __init__(self, api_key: str, model: str = EMBEDDING_MODEL) -> None:
        self._client = voyageai.Client(api_key=api_key)
        self._model = model

    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            result = self._client.embed(batch, model=self._model, input_type="document")
            vectors.extend(result.embeddings)
            tokens += int(result.total_tokens)
        return vectors, tokens

    def embed_query(self, text: str) -> list[float]:
        result = self._client.embed([text], model=self._model, input_type="query")
        return result.embeddings[0]
