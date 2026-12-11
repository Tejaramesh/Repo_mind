"""Sign-out revokes the web session on the server (not only in the browser)."""

import base64
import hashlib
import hmac
import json

import pytest

from app.config import get_settings


@pytest.mark.asyncio
async def test_signed_out_session_is_rejected_and_other_sessions_still_work(
    client, seed_users, session_for
):
    owner_a, _ = seed_users
    first = session_for(owner_a)
    second = session_for(owner_a)

    assert (await client.get("/me", headers=first)).status_code == 200

    resp = await client.post("/auth/logout", headers=first)
    assert resp.status_code == 204

    assert (await client.get("/me", headers=first)).status_code == 401
    assert (await client.get("/me", headers=second)).status_code == 200


@pytest.mark.asyncio
async def test_logout_without_a_session_is_refused(client):
    resp = await client.post("/auth/logout")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_session_issued_before_session_ids_is_rejected(client, seed_users):
    owner_a, _ = seed_users
    # A token signed with the same key but without a jti claim, as issued before this change.
    key = get_settings().session_signing_key.encode()
    body = json.dumps({"sub": owner_a, "exp": 4102444800}, separators=(",", ":")).encode()
    payload = base64.urlsafe_b64encode(body).rstrip(b"=").decode()
    sig = (
        base64.urlsafe_b64encode(hmac.new(key, payload.encode(), hashlib.sha256).digest())
        .rstrip(b"=")
        .decode()
    )
    resp = await client.get("/me", headers={"Authorization": f"Bearer {payload}.{sig}"})
    assert resp.status_code == 401
