"""Embedding client interface (T040, interface part only).

The Voyage implementation waits for spike S6 (T021), which confirms batch limits and dimensions.
Until S6 runs, only this Protocol exists, so fakes and services can be written against it.
"""

from typing import Protocol


class EmbeddingClient(Protocol):
    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        """Return one vector per text (input_type document) and the total token count."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Return one vector for a question (input_type query)."""
        ...
