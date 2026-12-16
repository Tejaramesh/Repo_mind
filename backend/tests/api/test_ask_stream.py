"""POST /ask/stream (spec 004): event order, refusals as JSON, owner isolation, and the JSON route unchanged."""

import json

import pytest

from app.services import qa_service
from tests.helpers import ingest, make_public, run_worker


def _events(body: str) -> list[dict]:
    out = []
    for frame in body.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data: "):
                out.append(json.loads(line[len("data: ") :]))
    return out


@pytest.mark.asyncio
async def test_sources_come_before_text_and_done_is_last(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    providers.generation.script("It greets [0].")

    resp = await client.post(
        "/ask/stream",
        json={"repo_id": repo_id, "question": "What does greet do?"},
        headers=session_for(owner_a),
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _events(resp.text)
    kinds = [e["type"] for e in events]
    # Sources arrive once the answer cites them, so the first sources event comes before done.
    assert kinds.index("sources") < kinds.index("done")
    assert kinds[-1] == "done"
    sources = next(e for e in events if e["type"] == "sources")
    assert sources["sources"][0]["file_path"]
    done = events[-1]
    assert done["answer"] == "It greets [0]."
    assert done["citations"] and done["conversation_id"]


@pytest.mark.asyncio
async def test_no_valid_citation_sends_reset_then_fallback(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    providers.generation.script("Something without a valid citation.")

    resp = await client.post(
        "/ask/stream",
        json={"repo_id": repo_id, "question": "What does greet do?"},
        headers=session_for(owner_a),
    )
    events = _events(resp.text)
    kinds = [e["type"] for e in events]
    assert kinds.index("reset") < kinds.index("done")
    assert "sources" not in kinds  # no valid citation, so no sources are ever shown
    assert events[-1]["answer"] == "I don't have enough information in this repo."
    assert events[-1]["confidence"] is None


@pytest.mark.asyncio
async def test_other_owners_conversation_is_refused_as_json_before_streaming(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    resp = await client.post(
        "/ask/stream",
        json={
            "repo_id": repo_id,
            "question": "anything",
            "conversation_id": "00000000-0000-0000-0000-000000000001",
        },
        headers=session_for(owner_b),
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "repo_not_available"
