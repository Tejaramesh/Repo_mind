"""Retrieve the top chunks for a question (T072, FR-021). Owner and repo scope come from access.

Hybrid: vector search and keyword search are merged by reciprocal rank. Each chunk keeps its vector
score (0.0 for keyword-only hits). The answer gate uses the best vector score, so a keyword-only hit
cannot pass the threshold by itself.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Any

from app.config import TOP_K
from app.db import access

RRF_K = 60
MAX_TERMS = 8
STOPWORDS = frozenset(
    "a an and are as at be but by can do does for from how i in is it its of on or so that the their "
    "this to was what when where which who why with you your project repo repository code file files "
    "about explain tell give show me my we our use used using".split()
)


@dataclass(frozen=True)
class Chunk:
    index: int  # position in the retrieved list; citations refer to this
    file_path: str
    start_line: int
    end_line: int
    content: str
    score: float  # vector score; 0.0 for a passage found only by keyword


def search_terms(question: str) -> list[str]:
    """Distinct lower-case words from the question that carry meaning, for keyword search."""
    terms: list[str] = []
    for word in re.findall(r"[A-Za-z0-9][A-Za-z0-9_.\-]*", question.lower()):
        word = word.strip(".-")
        if len(word) < 3 or word in STOPWORDS or word in terms:
            continue
        terms.append(word)
        if len(terms) == MAX_TERMS:
            break
    return terms


def _span(row: dict[str, Any]) -> tuple[str, int, int]:
    return (row["file_path"], row["start_line"], row["end_line"])


def merge(
    vector_rows: list[dict[str, Any]], keyword_rows: list[dict[str, Any]], k: int
) -> list[tuple[dict[str, Any], float]]:
    """Reciprocal-rank fusion. Returns (row, vector score) pairs, best first, at most k."""
    fused: dict[tuple[str, int, int], float] = {}
    rows: dict[tuple[str, int, int], dict[str, Any]] = {}
    vector_score: dict[tuple[str, int, int], float] = {}
    for rank, row in enumerate(vector_rows):
        span = _span(row)
        rows.setdefault(span, row)
        vector_score[span] = float(row["score"])
        fused[span] = fused.get(span, 0.0) + 1.0 / (RRF_K + rank + 1)
    for rank, row in enumerate(keyword_rows):
        span = _span(row)
        rows.setdefault(span, row)
        fused[span] = fused.get(span, 0.0) + 1.0 / (RRF_K + rank + 1)
    order = sorted(fused, key=lambda s: -fused[s])[:k]
    return [(rows[s], vector_score.get(s, 0.0)) for s in order]


def retrieve(embedding, owner_id: str, repo_id: uuid.UUID, question: str) -> list[Chunk]:
    vector = embedding.embed_query(question)
    vector_rows = access.search_chunks(owner_id, repo_id, vector, k=TOP_K)
    keyword_rows = access.keyword_chunks(owner_id, repo_id, search_terms(question), k=TOP_K)
    merged = merge(vector_rows, keyword_rows, TOP_K)
    return [
        Chunk(
            index=i,
            file_path=row["file_path"],
            start_line=row["start_line"],
            end_line=row["end_line"],
            content=row["content"],
            score=score,
        )
        for i, (row, score) in enumerate(merged)
    ]
