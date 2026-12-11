"""Private and missing repositories get byte-identical refusals; nothing is cloned or stored (T079, SC-006)."""

import pytest

from app.db import access
from app.github.client import Visibility
from tests.helpers import ingest


@pytest.mark.asyncio
async def test_private_and_missing_bodies_are_byte_identical(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    providers.visibility.set("acme", "private-one", Visibility.NOT_PUBLIC)
    # "missing-one" is unknown to the fake, which reports NOT_PUBLIC for it: the app cannot tell them apart.
    private = await ingest(client, session_for(owner_a), url="https://github.com/acme/private-one")
    missing = await ingest(client, session_for(owner_a), url="https://github.com/acme/missing-one")
    assert private.status_code == 404 and missing.status_code == 404
    assert private.content == missing.content
    assert private.json()["error"] == "repo_not_public"


@pytest.mark.asyncio
async def test_refusal_stores_nothing_and_never_clones(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    await ingest(client, session_for(owner_a), url="https://github.com/acme/private-one")
    assert access.list_repositories(owner_a) == []
    assert access.count_indexed_repositories(owner_a) == 0
    assert providers.cloner.calls == []
