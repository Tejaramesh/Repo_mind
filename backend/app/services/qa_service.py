"""Questions (T075). Order: repo lookup, readiness, rate limit, retrieval, answer, log."""

import time
import uuid

from app.agent.loop import AnswerUnavailable
from app.agent.tools import RepoTools
from app.api.deps import Principal
from app.api.errors import ApiError
from app.config import get_settings
from app.db import access
from app.llm.fallback import with_fallback
from app.observability.hashing import owner_hash
from app.observability.logging import log_event
from app.ratelimit import question_limiter
from app.retrieval.answer import answer_question
from app.retrieval.search import retrieve

# Development-only defaults. Production must set RETRIEVAL_MIN_SCORE and RETRIEVAL_HIGH_SCORE (T022).
DEV_MIN_SCORE = 0.3
DEV_HIGH_SCORE = 0.6


def thresholds() -> tuple[float, float]:
    s = get_settings()
    low = s.retrieval_min_score if s.retrieval_min_score is not None else DEV_MIN_SCORE
    high = s.retrieval_high_score if s.retrieval_high_score is not None else DEV_HIGH_SCORE
    return low, high


def ask(
    principal: Principal,
    repo_id: uuid.UUID,
    question: str,
    providers,
    conversation_id: uuid.UUID | None = None,
) -> dict:
    started = time.monotonic()
    owner_key = owner_hash(principal.owner_id)

    repo = access.get_repository(principal.owner_id, repo_id)
    if repo is None:
        raise ApiError(404, "repo_not_available", "This repository is not available to you.")
    if not repo["has_complete_index"]:
        status = access.latest_job_status(principal.owner_id, repo_id) or "queued"
        raise ApiError(
            409,
            "repo_not_ready",
            "Indexing is not finished for this repository.",
            extra={"status": status},
        )
    # Checked before retrieval, so a bad conversation ID costs no model call.
    if conversation_id is not None and not access.conversation_exists(
        principal.owner_id, repo_id, conversation_id
    ):
        raise ApiError(404, "conversation_not_found", "This conversation is not available to you.")

    allowed, retry_after = question_limiter.allow(principal.owner_id)
    if not allowed:
        raise ApiError(
            429,
            "rate_limited",
            "Too many questions. Wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    min_score, high_score = thresholds()
    try:
        chunks = retrieve(providers.embedding, principal.owner_id, repo_id, question)
        tools = RepoTools(principal.owner_id, repo_id, providers.embedding, chunks)
        generation = with_fallback(providers.generation, providers.fallback)
        result = answer_question(question, chunks, generation, min_score, high_score, tools=tools)
    except AnswerUnavailable as exc:
        log_event(
            "question",
            outcome="answer_unavailable",
            duration_ms=int((time.monotonic() - started) * 1000),
            owner_hash=owner_key,
            repo_id=str(repo_id),
            reason="AnswerUnavailable",
        )
        raise ApiError(
            503, "answer_unavailable", "RepoMind could not produce an answer. Try again."
        ) from exc

    citations = [
        {
            "file_path": c.file_path,
            "start_line": c.start_line,
            "end_line": c.end_line,
            "excerpt": c.excerpt,
        }
        for c in result.citations
    ]
    # Saved in the same transaction as a new conversation, so a failed save leaves nothing behind.
    saved_id = access.save_turn(
        principal.owner_id,
        repo_id,
        conversation_id,
        question.strip()[:80],
        question,
        result.answer,
        citations,
        result.confidence,
    )
    if saved_id is None:
        raise ApiError(404, "conversation_not_found", "This conversation is not available to you.")

    log_event(
        "question",
        outcome="fallback" if result.is_fallback else "answered",
        duration_ms=int((time.monotonic() - started) * 1000),
        owner_hash=owner_key,
        repo_id=str(repo_id),
    )
    return {
        "answer": result.answer,
        "citations": citations,
        "confidence": result.confidence,
        "conversation_id": str(saved_id),
    }
