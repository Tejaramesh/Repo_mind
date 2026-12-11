"""User B cannot ask about A's repository, and gets the same answer as for a missing one (T089, US3, SC-005)."""

import json
import uuid

import pytest

from app.services import qa_service
from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_b_gets_repo_not_available_for_a_repo(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    providers.generation.script(json.dumps({"answer": "secret", "citations": [{"chunk_index": 0}]}))

    as_b = await client.post(
        "/ask", json={"repo_id": repo_id, "question": "q"}, headers=session_for(owner_b)
    )
    missing = await client.post(
        "/ask", json={"repo_id": str(uuid.uuid4()), "question": "q"}, headers=session_for(owner_b)
    )
    assert as_b.status_code == 404
    assert as_b.json()["error"] == "repo_not_available"
    assert as_b.content == missing.content
    assert "secret" not in as_b.text
    assert providers.generation.call_count == 0
