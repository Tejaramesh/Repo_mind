"""Saved conversation history (spec 003): turns are saved, listed, opened, deleted, and cascade with the repo."""

import json

import pytest
from sqlalchemy import text

from app.agent.loop import AnswerUnavailable
from app.services import qa_service
from tests.helpers import ingest, make_public, run_worker

FALLBACK = "I don't have enough information in this repo."


async def _ready_repo(client, providers, headers) -> str:
    make_public(providers)
    repo_id = (await ingest(client, headers)).json()["repo_id"]
    run_worker(providers)
    return repo_id


async def _ask(client, headers, repo_id, question, conversation_id=None):
    body = {"repo_id": repo_id, "question": question}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return await client.post("/ask", json=body, headers=headers)


@pytest.mark.asyncio
async def test_first_question_creates_a_conversation_and_saves_the_turn(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    headers = session_for(owner_a)
    repo_id = await _ready_repo(client, providers, headers)
    providers.generation.script(
        json.dumps({"answer": "It greets.", "citations": [{"chunk_index": 0}]})
    )

    ask = await _ask(client, headers, repo_id, "What does greet do?")
    assert ask.status_code == 200
    conversation_id = ask.json()["conversation_id"]

    listing = await client.get(f"/repos/{repo_id}/conversations", headers=headers)
    assert listing.status_code == 200
    rows = listing.json()
    assert [row["id"] for row in rows] == [conversation_id]
    assert rows[0]["title"] == "What does greet do?"
    assert rows[0]["turn_count"] == 1

    opened = await client.get(f"/conversations/{conversation_id}", headers=headers)
    assert opened.status_code == 200
    detail = opened.json()
    assert detail["repo_id"] == repo_id
    turn = detail["turns"][0]
    assert turn["question"] == "What does greet do?"
    assert turn["answer"] == "It greets."
    assert turn["confidence"] in ("high", "low")
    assert turn["citations"][0]["file_path"]
    assert turn["citations"][0]["excerpt"]


@pytest.mark.asyncio
async def test_follow_up_appends_to_the_same_conversation(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    repo_id = await _ready_repo(client, providers, headers)

    first = await _ask(client, headers, repo_id, "How is the moon colonised?")
    conversation_id = first.json()["conversation_id"]
    second = await _ask(client, headers, repo_id, "And Mars?", conversation_id)
    assert second.json()["conversation_id"] == conversation_id

    detail = (await client.get(f"/conversations/{conversation_id}", headers=headers)).json()
    assert [turn["question"] for turn in detail["turns"]] == [
        "How is the moon colonised?",
        "And Mars?",
    ]
    assert all(turn["answer"] == FALLBACK for turn in detail["turns"])
    assert all(turn["confidence"] is None for turn in detail["turns"])

    rows = (await client.get(f"/repos/{repo_id}/conversations", headers=headers)).json()
    assert rows[0]["turn_count"] == 2


@pytest.mark.asyncio
async def test_failed_answer_saves_nothing(
    client, providers, seed_users, session_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    repo_id = await _ready_repo(client, providers, headers)

    def unavailable(*args, **kwargs):
        raise AnswerUnavailable()

    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    monkeypatch.setattr(qa_service, "answer_question", unavailable)
    ask = await _ask(client, headers, repo_id, "anything")
    assert ask.status_code == 503
    assert ask.json()["error"] == "answer_unavailable"

    rows = (await client.get(f"/repos/{repo_id}/conversations", headers=headers)).json()
    assert rows == []


@pytest.mark.asyncio
async def test_conversation_id_from_another_repo_is_refused_before_any_model_call(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    repo_one = await _ready_repo(client, providers, headers)
    make_public(providers, name="other-repo")
    repo_two = (await ingest(client, headers, url="https://github.com/acme/other-repo")).json()[
        "repo_id"
    ]
    run_worker(providers)

    conversation_id = (await _ask(client, headers, repo_one, "first")).json()["conversation_id"]
    calls_before = providers.generation.call_count

    wrong = await _ask(client, headers, repo_two, "second", conversation_id)
    assert wrong.status_code == 404
    assert wrong.json()["error"] == "conversation_not_found"
    assert providers.generation.call_count == calls_before


@pytest.mark.asyncio
async def test_delete_removes_the_conversation_and_its_turns(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    repo_id = await _ready_repo(client, providers, headers)
    conversation_id = (await _ask(client, headers, repo_id, "keep or drop")).json()[
        "conversation_id"
    ]

    deleted = await client.delete(f"/conversations/{conversation_id}", headers=headers)
    assert deleted.status_code == 204

    after = await client.get(f"/conversations/{conversation_id}", headers=headers)
    assert after.status_code == 404
    assert after.json()["error"] == "conversation_not_found"
    again = await client.delete(f"/conversations/{conversation_id}", headers=headers)
    assert again.status_code == 404


@pytest.mark.asyncio
async def test_deleting_the_repository_deletes_its_conversations(
    client, providers, seed_users, session_for, owner_engine
) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    repo_id = await _ready_repo(client, providers, headers)
    await _ask(client, headers, repo_id, "one")
    await _ask(client, headers, repo_id, "two")

    deleted = await client.delete(f"/repos/{repo_id}", headers=headers)
    assert deleted.status_code in (200, 204)

    with owner_engine.connect() as conn:
        conversations = conn.execute(text("SELECT count(*) FROM conversations")).scalar_one()
        turns = conn.execute(text("SELECT count(*) FROM conversation_turns")).scalar_one()
    assert conversations == 0
    assert turns == 0


@pytest.mark.asyncio
async def test_listing_is_newest_first(client, providers, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    repo_id = await _ready_repo(client, providers, headers)
    first = (await _ask(client, headers, repo_id, "first topic")).json()["conversation_id"]
    second = (await _ask(client, headers, repo_id, "second topic")).json()["conversation_id"]
    # A follow-up on the first conversation makes it the most recently updated.
    await _ask(client, headers, repo_id, "follow up", first)

    rows = (await client.get(f"/repos/{repo_id}/conversations", headers=headers)).json()
    assert [row["id"] for row in rows] == [first, second]
