"""Every data route depends on the Principal dependency (T094, FR-002, SC-015).

Checked by calling each route in the OpenAPI schema with no credential. Only the three sign-in routes may
answer without one.
"""

import uuid

import pytest

# Liveness only: no data and no configuration.
PUBLIC = {"/health"}

SIGN_IN = {
    "/auth/github/login",
    "/auth/github/callback",
    "/auth/exchange",
    "/auth/mcp/login",
    "/auth/mcp/exchange",
}


@pytest.mark.asyncio
async def test_every_non_sign_in_route_refuses_missing_credential(client, app) -> None:
    schema = app.openapi()
    checked = 0
    for path, ops in schema["paths"].items():
        if path in SIGN_IN or path in PUBLIC:
            continue
        concrete = path.replace("{repo_id}", str(uuid.uuid4())).replace(
            "{job_id}", str(uuid.uuid4())
        )
        concrete = concrete.replace("{token_id}", str(uuid.uuid4())).replace("{file_path}", "x.py")
        for method in ops:
            if method not in ("get", "post", "delete"):
                continue
            resp = await client.request(method.upper(), concrete, json={})
            assert resp.status_code == 401, (
                f"{method.upper()} {path} answered {resp.status_code} without a credential"
            )
            assert resp.json()["error"] == "unauthenticated"
            checked += 1
    assert checked >= 4
