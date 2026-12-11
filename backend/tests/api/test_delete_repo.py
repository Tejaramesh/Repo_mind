"""Deletion is reported only after commit; failures roll back; GitHub is never contacted (T102)."""

import json
import uuid

import pytest

from app.db import access
from app.services import qa_service
from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_delete_then_question_and_impact_return_not_available(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    headers = session_for(owner_a)
    repo_id = (await ingest(client, headers)).json()["repo_id"]
    run_worker(providers)
    providers.generation.script(json.dumps({"answer": "ok", "citations": [{"chunk_index": 0}]}))
    before = await client.post("/ask", json={"repo_id": repo_id, "question": "q"}, headers=headers)
    assert before.status_code == 200

    calls_before_delete = list(providers.visibility.calls)
    resp = await client.delete(f"/repos/{repo_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"deleted": True, "repo_id": repo_id}
    assert providers.visibility.calls == calls_before_delete  # GitHub never contacted on delete

    after = await client.post("/ask", json={"repo_id": repo_id, "question": "q"}, headers=headers)
    assert after.status_code == 404
    assert after.json()["error"] == "repo_not_available"


@pytest.mark.asyncio
async def test_injected_deletion_failure_returns_500_and_keeps_rows(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    headers = session_for(owner_a)
    repo_id = (await ingest(client, headers)).json()["repo_id"]
    run_worker(providers)

    from app.services import repo_service

    original = access.delete_repository_transaction

    def failing_delete(owner_id, rid, **kwargs):
        return original(owner_id, rid, fault_injection=True)

    monkeypatch.setattr(access, "delete_repository_transaction", failing_delete)
    resp = await client.delete(f"/repos/{repo_id}", headers=headers)
    assert resp.status_code == 500
    assert resp.json()["error"] == "deletion_failed"
    assert "did not complete" in resp.json()["message"]
    monkeypatch.setattr(access, "delete_repository_transaction", original)
    repo = access.get_repository(owner_a, uuid.UUID(repo_id))
    assert repo is not None and repo["has_complete_index"] is True
    assert repo_service  # module imported for the route under test


@pytest.mark.asyncio
async def test_foreign_and_unknown_ids_get_the_same_response(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    foreign = await client.delete(f"/repos/{repo_id}", headers=session_for(owner_b))
    unknown = await client.delete(f"/repos/{uuid.uuid4()}", headers=session_for(owner_b))
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.content == unknown.content
    assert foreign.json()["error"] == "repo_not_available"
