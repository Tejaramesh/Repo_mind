"""Questions (T075). Order: repo lookup, readiness, rate limit, retrieval, answer, log."""

import time
import uuid
from collections.abc import Iterator
from typing import Any

from app.agent.loop import AnswerUnavailable, stream_tool_loop
from app.agent.tools import RepoTools
from app.api.deps import Principal
from app.api.errors import ApiError
from app.config import get_settings
from app.db import access
from app.llm.fallback import with_fallback
from app.observability.hashing import owner_hash
from app.observability.logging import log_event
from app.ratelimit import question_limiter
from app.retrieval.answer import EXCERPT_CHARS, FALLBACK, _confidence, answer_question
from app.retrieval.search import Chunk, retrieve
from app.retrieval.stream_answer import STREAM_RULES, cited_chunks, finish, stream_user_prompt

# Development-only defaults. Production must set RETRIEVAL_MIN_SCORE and RETRIEVAL_HIGH_SCORE (T022).
DEV_MIN_SCORE = 0.3
DEV_HIGH_SCORE = 0.6


def thresholds() -> tuple[float, float]:
    s = get_settings()
    low = s.retrieval_min_score if s.retrieval_min_score is not None else DEV_MIN_SCORE
    high = s.retrieval_high_score if s.retrieval_high_score is not None else DEV_HIGH_SCORE
    return low, high


def _precheck(principal: Principal, repo_id: uuid.UUID, conversation_id: uuid.UUID | None) -> None:
    """Refusals shared by the JSON and streaming routes. Raised before any model call."""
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


def ask(
    principal: Principal,
    repo_id: uuid.UUID,
    question: str,
    providers,
    conversation_id: uuid.UUID | None = None,
) -> dict:
    started = time.monotonic()
    owner_key = owner_hash(principal.owner_id)

    _precheck(principal, repo_id, conversation_id)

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


def ask_stream(
    principal: Principal,
    repo_id: uuid.UUID,
    question: str,
    providers,
    conversation_id: uuid.UUID | None = None,
) -> Iterator[dict[str, Any]]:
    """Streaming answer (spec 004). Refusals raise here, before any event, as normal JSON errors.

    The iterator yields sources, status, text, reset, done, or error events. Each question is checked
    before the stream starts; a turn is saved only after its citations are checked, so a failed stream
    saves nothing.
    """
    _precheck(principal, repo_id, conversation_id)
    return _stream_events(principal, repo_id, question, providers, conversation_id)


def _source(chunk: Chunk) -> dict[str, Any]:
    return {
        "file_path": chunk.file_path,
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
        "excerpt": chunk.content[:EXCERPT_CHARS],
    }


def _stream_events(
    principal: Principal,
    repo_id: uuid.UUID,
    question: str,
    providers,
    conversation_id: uuid.UUID | None,
) -> Iterator[dict[str, Any]]:
    started = time.monotonic()
    owner_key = owner_hash(principal.owner_id)
    try:
        min_score, high_score = thresholds()
        chunks = retrieve(providers.embedding, principal.owner_id, repo_id, question)
        top = max((c.score for c in chunks), default=0.0)
        if not chunks or top < min_score:
            # Below the relevance gate no model call is made, so no sources or status are sent.
            yield from _finish_turn(
                principal,
                repo_id,
                question,
                conversation_id,
                FALLBACK,
                [],
                None,
                started,
                owner_key,
            )
            return

        tools = RepoTools(principal.owner_id, repo_id, providers.embedding, chunks)
        generation = with_fallback(providers.generation, providers.fallback)
        # Sources are sent only when the answer cites them (a valid [n] marker), so a fallback never shows any.
        raw = ""
        announced: set[int] = set()
        loop = stream_tool_loop(
            generation, STREAM_RULES, stream_user_prompt(question, chunks), tools=tools
        )
        while True:
            try:
                event = next(loop)
            except StopIteration as stop:
                raw = stop.value
                break
            if event["type"] == "text":
                raw += event["text"]
                found = cited_chunks(raw, tools.evidence, announced)
                if found:
                    yield {"type": "sources", "sources": [_source(c) for c in found]}
            elif event["type"] == "reset":
                # Text before a tool round or a retry is discarded, so its sources are withdrawn too.
                raw = ""
                announced = set()
                yield event
            else:
                yield event
        text, citations = finish(raw, tools.evidence)
        if not citations:
            # Text may already be on screen; the fallback replaces it, as the spec requires.
            yield {"type": "reset"}
            yield from _finish_turn(
                principal,
                repo_id,
                question,
                conversation_id,
                FALLBACK,
                [],
                None,
                started,
                owner_key,
            )
            return
        confidence = _confidence(top, min_score, high_score)
        yield from _finish_turn(
            principal,
            repo_id,
            question,
            conversation_id,
            text,
            citations,
            confidence,
            started,
            owner_key,
        )
    except AnswerUnavailable:
        log_event(
            "question",
            outcome="answer_unavailable",
            duration_ms=int((time.monotonic() - started) * 1000),
            owner_hash=owner_key,
            repo_id=str(repo_id),
            reason="AnswerUnavailable",
        )
        yield _error("answer_unavailable")
    except Exception:  # noqa: BLE001 - fixed reason code; exception text is never sent or logged
        log_event(
            "question",
            outcome="error",
            duration_ms=int((time.monotonic() - started) * 1000),
            owner_hash=owner_key,
            repo_id=str(repo_id),
            reason="internal_error",
        )
        yield _error("internal_error")


def _error(code: str) -> dict[str, Any]:
    return {
        "type": "error",
        "error": code,
        "message": "RepoMind could not produce an answer. Try again.",
    }


def _finish_turn(
    principal: Principal,
    repo_id: uuid.UUID,
    question: str,
    conversation_id: uuid.UUID | None,
    text: str,
    citations: list,
    confidence: str | None,
    started: float,
    owner_key: str,
) -> Iterator[dict[str, Any]]:
    cited = [
        {
            "file_path": c.file_path,
            "start_line": c.start_line,
            "end_line": c.end_line,
            "excerpt": c.excerpt,
        }
        for c in citations
    ]
    saved_id = access.save_turn(
        principal.owner_id,
        repo_id,
        conversation_id,
        question.strip()[:80],
        question,
        text,
        cited,
        confidence,
    )
    if saved_id is None:
        yield {
            "type": "error",
            "error": "conversation_not_found",
            "message": "This conversation is not available to you.",
        }
        return
    log_event(
        "question",
        outcome="fallback" if confidence is None else "answered",
        duration_ms=int((time.monotonic() - started) * 1000),
        owner_hash=owner_key,
        repo_id=str(repo_id),
    )
    yield {
        "type": "done",
        "answer": text,
        "citations": cited,
        "confidence": confidence,
        "conversation_id": str(saved_id),
    }
