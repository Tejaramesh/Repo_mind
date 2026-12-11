"""GitHub 403, 429, 5xx, or timeouts never look like a refusal (T081, contract 503 visibility_check_unavailable)."""

import pytest

from app.github.client import Visibility
from tests.helpers import ingest


@pytest.mark.asyncio
async def test_unavailable_check_returns_503_and_stores_nothing(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    providers.visibility.set("acme", "small-repo", Visibility.UNAVAILABLE)
    resp = await ingest(client, session_for(owner_a))
    assert resp.status_code == 503
    assert resp.json()["error"] == "visibility_check_unavailable"
    assert resp.json()["error"] != "repo_not_public"
    assert providers.cloner.calls == []
