"""US1 scenarios 3 and 4: cited answers and the exact fallback (T054, SC-004)."""

import json

import pytest

from app.services import qa_service
from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_answer_carries_citations_from_retrieved_chunks(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    resp = await ingest(client, session_for(owner_a))
    repo_id = resp.json()["repo_id"]
    run_worker(providers)

    providers.generation.script(
        json.dumps({"answer": "It greets.", "citations": [{"chunk_index": 0}]})
    )
    ask = await client.post(
        "/ask",
        json={"repo_id": repo_id, "question": "What does greet do?"},
        headers=session_for(owner_a),
    )
    assert ask.status_code == 200
    body = ask.json()
    assert body["answer"] == "It greets."
    assert body["confidence"] in ("high", "low")
    citation = body["citations"][0]
    assert citation["file_path"] in {"app/main.py", "app/config.py", "README.md"}
    assert citation["start_line"] >= 1 and citation["end_line"] >= citation["start_line"]
    assert citation["excerpt"]


@pytest.mark.asyncio
async def test_unrelated_question_returns_exact_fallback(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)

    # Default development thresholds (0.3 / 0.6). Random fake vectors score below the minimum.
    ask = await client.post(
        "/ask",
        json={"repo_id": repo_id, "question": "How is the moon colonised?"},
        headers=session_for(owner_a),
    )
    assert ask.status_code == 200
    body = ask.json()
    assert body["answer"] == "I don't have enough information in this repo."
    assert body["citations"] == []
    assert body["confidence"] is None
    assert body["conversation_id"]  # the fallback is saved as a turn too (spec 003)
    assert providers.generation.call_count == 0
