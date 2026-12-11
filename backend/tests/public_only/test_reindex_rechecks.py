"""A repository made private after indexing is refused on re-index; its old index keeps answering (T082, FR-038, SC-008)."""

import pytest

from app.github.client import Visibility
from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_reindex_refused_when_now_private_and_old_index_still_answers(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    headers = session_for(owner_a)
    repo_id = (await ingest(client, headers)).json()["repo_id"]
    run_worker(providers)

    providers.visibility.set("acme", "small-repo", Visibility.NOT_PUBLIC)
    resp = await ingest(client, headers)
    assert resp.status_code == 404
    assert resp.json()["error"] == "repo_not_public"

    ask = await client.post(
        "/ask", json={"repo_id": repo_id, "question": "anything"}, headers=headers
    )
    assert ask.status_code == 200
