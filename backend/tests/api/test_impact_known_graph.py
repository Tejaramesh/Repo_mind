"""Known dependents and depths on the fixture repository (T113, US6 scenario 1, SC-010)."""

import pytest

from app.github.client import Visibility
from tests.fakes.github import FIXTURES, FakeCloner
from tests.helpers import ingest, run_worker


@pytest.fixture
async def repo(client, providers, seed_users, session_for):
    owner_a, _ = seed_users
    providers.visibility.set("acme", "impact-repo", Visibility.PUBLIC)
    providers.cloner = FakeCloner(source=FIXTURES / "impact_repo")
    headers = session_for(owner_a)
    repo_id = (await ingest(client, headers, url="https://github.com/acme/impact-repo")).json()[
        "repo_id"
    ]
    run_worker(providers)
    return headers, repo_id


@pytest.mark.asyncio
async def test_python_known_dependents_and_depths(client, repo) -> None:
    headers, repo_id = repo
    body = (
        await client.post(
            "/impact", json={"repo_id": repo_id, "file_path": "pkg/core.py"}, headers=headers
        )
    ).json()
    assert body["dependents"] == [
        {"file_path": "pkg/service.py", "depth": 1},
        {"file_path": "app.py", "depth": 2},
    ]


@pytest.mark.asyncio
async def test_typescript_known_dependents_and_depths(client, repo) -> None:
    headers, repo_id = repo
    body = (
        await client.post(
            "/impact", json={"repo_id": repo_id, "file_path": "web/util.ts"}, headers=headers
        )
    ).json()
    assert body["dependents"] == [
        {"file_path": "web/main.ts", "depth": 1},
        {"file_path": "web/page.ts", "depth": 2},
    ]
