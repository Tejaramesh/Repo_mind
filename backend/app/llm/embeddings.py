"""Embedding client interface (T040, interface part only).

Implementations: openrouter_embeddings.py (the configured provider), with gemini_embeddings.py and
local_embeddings.py selectable by EMBEDDING_PROVIDER. Fakes and services are written against this Protocol.
"""

from typing import Protocol


class EmbeddingClient(Protocol):
    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        """Return one vector per text (input_type document) and the total token count."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Return one vector for a question (input_type query)."""
        ...
