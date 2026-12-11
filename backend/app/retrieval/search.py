"""Retrieve the top chunks for a question (T072, FR-021). Owner and repo scope come from access."""

import uuid
from dataclasses import dataclass

from app.config import TOP_K
from app.db import access


@dataclass(frozen=True)
class Chunk:
    index: int  # position in the retrieved list; citations refer to this
    file_path: str
    start_line: int
    end_line: int
    content: str
    score: float


def retrieve(embedding, owner_id: str, repo_id: uuid.UUID, question: str) -> list[Chunk]:
    vector = embedding.embed_query(question)
    rows = access.search_chunks(owner_id, repo_id, vector, k=TOP_K)
    return [
        Chunk(
            index=i,
            file_path=r["file_path"],
            start_line=r["start_line"],
            end_line=r["end_line"],
            content=r["content"],
            score=float(r["score"]),
        )
        for i, r in enumerate(rows)
    ]
