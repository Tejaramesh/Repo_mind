"""US1 scenario 1: indexing needs explicit authorization (T051, FR-007)."""

import pytest

from app.db import access
from tests.helpers import REPO_URL, ingest, make_public


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmed", [None, False, "true", 1])
async def test_missing_or_non_true_authorization_is_refused(
    client, providers, seed_users, session_for, confirmed
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    resp = await ingest(client, session_for(owner_a), confirmed=confirmed)
    assert resp.status_code == 400
    assert resp.json()["error"] == "authorization_required"
    assert access.list_repositories(owner_a) == []


@pytest.mark.asyncio
async def test_refused_request_creates_no_job(client, providers, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    await ingest(client, session_for(owner_a), confirmed=False)
    assert access.count_indexed_repositories(owner_a) == 0
    assert providers.cloner.calls == []


@pytest.mark.asyncio
async def test_body_owner_id_is_ignored(client, providers, seed_users, session_for) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    resp = await client.post(
        "/ingest",
        json={"url": REPO_URL, "authorization_confirmed": True, "owner_id": owner_b},
        headers=session_for(owner_a),
    )
    assert resp.status_code == 202
    assert access.list_repositories(owner_b) == []
    assert len(access.list_repositories(owner_a)) == 1
