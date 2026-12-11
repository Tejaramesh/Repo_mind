"""Deterministic fake EmbeddingClient (T044). Vectors come from SHA-256; no network."""

import hashlib
import math

from app.config import EMBEDDING_DIM


def vector_for(text: str) -> list[float]:
    values: list[float] = []
    counter = 0
    while len(values) < EMBEDDING_DIM:
        digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
        values.extend((b - 127.5) / 127.5 for b in digest)
        counter += 1
    values = values[:EMBEDDING_DIM]
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


class FakeEmbeddingClient:
    def __init__(self) -> None:
        self.document_calls = 0
        self.query_calls = 0
        self.tokens_per_text = 10

    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        self.document_calls += 1
        return [vector_for(t) for t in texts], self.tokens_per_text * len(texts)

    def embed_query(self, text: str) -> list[float]:
        self.query_calls += 1
        return vector_for(text)
