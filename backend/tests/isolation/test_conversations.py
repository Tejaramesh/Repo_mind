"""Saved conversations are owner-only (spec 003, US3, constitution I). B gets the same answer as for a missing ID."""

import os
import uuid

import pytest
from sqlalchemy import text

from app.db.session import make_engine
from tests.helpers import ingest, make_public, run_worker

SECRET_TITLE = "private question about payroll"


async def _a_conversation(client, providers, owner_headers) -> tuple[str, str]:
    make_public(providers)
    repo_id = (await ingest(client, owner_headers)).json()["repo_id"]
    run_worker(providers)
    ask = await client.post(
        "/ask",
        json={"repo_id": repo_id, "question": SECRET_TITLE},
        headers=owner_headers,
    )
    assert ask.status_code == 200
    return repo_id, ask.json()["conversation_id"]


@pytest.mark.asyncio
async def test_b_cannot_list_a_repos_conversations(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    repo_id, _ = await _a_conversation(client, providers, session_for(owner_a))

    as_b = await client.get(f"/repos/{repo_id}/conversations", headers=session_for(owner_b))
    missing = await client.get(f"/repos/{uuid.uuid4()}/conversations", headers=session_for(owner_b))
    assert as_b.status_code == 404
    assert as_b.json()["error"] == "repo_not_available"
    assert as_b.content == missing.content
    assert SECRET_TITLE not in as_b.text


@pytest.mark.asyncio
async def test_b_cannot_open_a_conversation(client, providers, seed_users, session_for) -> None:
    owner_a, owner_b = seed_users
    _, conversation_id = await _a_conversation(client, providers, session_for(owner_a))

    as_b = await client.get(f"/conversations/{conversation_id}", headers=session_for(owner_b))
    missing = await client.get(f"/conversations/{uuid.uuid4()}", headers=session_for(owner_b))
    assert as_b.status_code == 404
    assert as_b.json()["error"] == "conversation_not_found"
    assert as_b.content == missing.content
    assert SECRET_TITLE not in as_b.text


@pytest.mark.asyncio
async def test_b_cannot_delete_a_conversation(client, providers, seed_users, session_for) -> None:
    owner_a, owner_b = seed_users
    _, conversation_id = await _a_conversation(client, providers, session_for(owner_a))

    as_b = await client.delete(f"/conversations/{conversation_id}", headers=session_for(owner_b))
    assert as_b.status_code == 404
    assert as_b.json()["error"] == "conversation_not_found"

    still_there = await client.get(
        f"/conversations/{conversation_id}", headers=session_for(owner_a)
    )
    assert still_there.status_code == 200


@pytest.mark.asyncio
async def test_b_cannot_ask_with_a_conversation_id(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    repo_a, conversation_id = await _a_conversation(client, providers, session_for(owner_a))
    calls_before = providers.generation.call_count

    as_b = await client.post(
        "/ask",
        json={"repo_id": repo_a, "question": "follow up", "conversation_id": conversation_id},
        headers=session_for(owner_b),
    )
    assert as_b.status_code == 404
    assert as_b.json()["error"] in ("repo_not_available", "conversation_not_found")
    assert providers.generation.call_count == calls_before


@pytest.mark.asyncio
async def test_app_role_sees_no_conversations_without_an_owner_context(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    await _a_conversation(client, providers, session_for(owner_a))

    engine = make_engine(os.environ["TEST_DATABASE_URL"])
    try:
        with engine.connect() as conn:
            visible = conn.execute(text("SELECT count(*) FROM conversations")).scalar_one()
            turns = conn.execute(text("SELECT count(*) FROM conversation_turns")).scalar_one()
    finally:
        engine.dispose()
    assert visible == 0
    assert turns == 0
