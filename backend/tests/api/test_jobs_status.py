"""US1 scenario 2: job reference immediately; status; summary only when done (T052, FR-008, FR-016)."""

import pytest

from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_submission_returns_job_immediately_and_status_moves_to_done(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    headers = session_for(owner_a)

    resp = await ingest(client, headers)
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "queued"
    job_id = body["job_id"]

    queued = (await client.get(f"/jobs/{job_id}", headers=headers)).json()
    assert queued["status"] == "queued"
    assert queued["summary"] is None

    assert run_worker(providers) is True
    done = (await client.get(f"/jobs/{job_id}", headers=headers)).json()
    assert done["status"] == "done"
    assert done["summary"]["files_indexed"] >= 1
    assert isinstance(done["summary"]["skipped"], list)


@pytest.mark.asyncio
async def test_foreign_job_is_not_found(client, providers, seed_users, session_for) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    job_id = (await ingest(client, session_for(owner_a))).json()["job_id"]
    resp = await client.get(f"/jobs/{job_id}", headers=session_for(owner_b))
    assert resp.status_code == 404
    assert resp.json()["error"] == "job_not_found"


@pytest.mark.asyncio
async def test_unknown_job_id_is_not_found(client, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    resp = await client.get("/jobs/not-a-uuid", headers=session_for(owner_a))
    assert resp.status_code == 404
    assert resp.json()["error"] == "job_not_found"
