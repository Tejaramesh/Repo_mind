"""A public repository is accepted for any signed-in user with no installation or approval (T080, US2 scenario 3)."""

import pytest

from app.github.client import Visibility
from tests.helpers import ingest


@pytest.mark.asyncio
async def test_public_repo_accepted_for_any_signed_in_user(
    client, providers, seed_users, session_for
) -> None:
    _, owner_b = seed_users
    providers.visibility.set("acme", "small-repo", Visibility.PUBLIC)
    resp = await ingest(client, session_for(owner_b))
    assert resp.status_code == 202
