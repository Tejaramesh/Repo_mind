"""US1 / FR-027: 20 questions per minute per owner (T056, SC-012)."""

import json

import pytest

from app.ratelimit import SlidingWindowLimiter, question_limiter
from app.services import qa_service
from tests.helpers import ingest, make_public, run_worker


def test_limiter_allows_twenty_then_refuses_with_retry_after() -> None:
    now = [1000.0]
    limiter = SlidingWindowLimiter(limit=20, window_seconds=60, clock=lambda: now[0])
    for _ in range(20):
        assert limiter.allow("owner-a") == (True, 0)
    allowed, retry = limiter.allow("owner-a")
    assert allowed is False
    assert 1 <= retry <= 60
    assert limiter.allow("owner-b") == (True, 0)


def test_limiter_window_slides() -> None:
    now = [1000.0]
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    limiter.allow("k")
    limiter.allow("k")
    assert limiter.allow("k")[0] is False
    now[0] += 61
    assert limiter.allow("k") == (True, 0)


@pytest.mark.asyncio
async def test_twenty_one_questions_in_a_minute_are_refused(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    question_limiter.reset()
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    headers = session_for(owner_a)

    for _ in range(20):
        providers.generation.script(json.dumps({"answer": "ok", "citations": []}))
        ok = await client.post("/ask", json={"repo_id": repo_id, "question": "q"}, headers=headers)
        assert ok.status_code == 200
    refused = await client.post("/ask", json={"repo_id": repo_id, "question": "q"}, headers=headers)
    assert refused.status_code == 429
    assert refused.json()["error"] == "rate_limited"
    assert int(refused.headers["Retry-After"]) >= 1
    question_limiter.reset()
