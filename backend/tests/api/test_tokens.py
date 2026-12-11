"""Personal access tokens: shown once, never listed, revocable, session-only management (T123)."""

import uuid

import pytest

from tests.helpers import ingest, make_public, run_worker


async def _create(client, headers, label="laptop"):
    resp = await client.post("/tokens", json={"label": label}, headers=headers)
    assert resp.status_code == 201
    return resp.json()


@pytest.mark.asyncio
async def test_token_is_returned_once_and_never_listed(client, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    created = await _create(client, headers)
    token = created["token"]
    assert token.startswith("rmpat_")

    listed = await client.get("/tokens", headers=headers)
    assert listed.status_code == 200
    rows = listed.json()
    assert [r["label"] for r in rows] == ["laptop"]
    assert set(rows[0]) == {"id", "label", "created_at", "last_used_at", "revoked_at"}
    assert token not in listed.text
    assert "token_hash" not in listed.text


@pytest.mark.asyncio
async def test_personal_access_token_cannot_manage_tokens(client, seed_users, pat_for) -> None:
    owner_a, _ = seed_users
    headers = pat_for(owner_a)
    assert (await client.post("/tokens", json={"label": "x"}, headers=headers)).status_code == 401
    assert (await client.get("/tokens", headers=headers)).status_code == 401


@pytest.mark.asyncio
async def test_label_length_is_enforced(client, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    headers = session_for(owner_a)
    assert (await client.post("/tokens", json={"label": ""}, headers=headers)).status_code == 400
    too_long = await client.post("/tokens", json={"label": "x" * 65}, headers=headers)
    assert too_long.status_code == 400
    assert too_long.json()["error"] == "invalid_request"


@pytest.mark.asyncio
async def test_revoked_token_is_refused_on_data_routes(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    session = session_for(owner_a)
    make_public(providers)
    repo_id = (await ingest(client, session)).json()["repo_id"]
    run_worker(providers)

    token = (await _create(client, session))["token"]
    pat = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/repos", headers=pat)).status_code == 200

    token_id = next(r["id"] for r in (await client.get("/tokens", headers=session)).json())
    revoked = await client.delete(f"/tokens/{token_id}", headers=session)
    assert revoked.status_code == 200
    assert revoked.json() == {"revoked": True}

    after = await client.post("/ask", json={"repo_id": repo_id, "question": "q"}, headers=pat)
    assert after.status_code == 401
    assert after.json()["error"] == "unauthenticated"
    assert token not in after.text


@pytest.mark.asyncio
async def test_unknown_and_foreign_token_ids_get_the_same_404(
    client, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    foreign_id = (await _create(client, session_for(owner_a)))["id"]
    # Owner B's copy of the same request: foreign ID and unknown ID must look identical.
    foreign = await client.delete(f"/tokens/{foreign_id}", headers=session_for(owner_b))
    unknown = await client.delete(f"/tokens/{uuid.uuid4()}", headers=session_for(owner_b))
    not_a_uuid = await client.delete("/tokens/not-a-uuid", headers=session_for(owner_b))
    assert foreign.status_code == unknown.status_code == not_a_uuid.status_code == 404
    assert foreign.json()["error"] == unknown.json()["error"] == "token_not_found"
    assert foreign.content == unknown.content
    # The owner's token is still active: a foreign revoke changed nothing.
    assert (await client.get("/tokens", headers=session_for(owner_a))).json()[0][
        "revoked_at"
    ] is None
