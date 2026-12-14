"""Impact responses: not-in-index, non-analysed types, scope note on every result (T112)."""

import pytest

from app.github.client import Visibility
from app.ingestion.discovery import discover  # noqa: F401  (ensures module import path is valid)
from tests.fakes.github import FIXTURES, FakeCloner
from tests.helpers import ingest, run_worker

SCOPE = "This analysis is file-level. It does not assess individual functions or call graphs."


@pytest.fixture
async def indexed_impact_repo(client, providers, seed_users, session_for):
    owner_a, _ = seed_users
    providers.visibility.set("acme", "impact-repo", Visibility.PUBLIC)
    providers.cloner = FakeCloner(source=FIXTURES / "impact_repo")
    headers = session_for(owner_a)
    repo_id = (await ingest(client, headers, url="https://github.com/acme/impact-repo")).json()[
        "repo_id"
    ]
    run_worker(providers)
    return owner_a, headers, repo_id


@pytest.mark.asyncio
async def test_unindexed_file_returns_404_file_not_in_index(client, indexed_impact_repo) -> None:
    _, headers, repo_id = indexed_impact_repo
    resp = await client.post(
        "/impact", json={"repo_id": repo_id, "file_path": "nope.py"}, headers=headers
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "file_not_in_index"
    assert resp.json()["message"] == "This file is not in the index."


@pytest.mark.asyncio
async def test_markdown_file_gets_an_analysis_not_not_available(
    client, indexed_impact_repo
) -> None:
    _, headers, repo_id = indexed_impact_repo
    body = (
        await client.post(
            "/impact", json={"repo_id": repo_id, "file_path": "README.md"}, headers=headers
        )
    ).json()
    assert body["dependency_info"] == "available"
    assert isinstance(body["dependents"], list)
    assert body["scope_note"] == SCOPE


@pytest.mark.asyncio
async def test_every_result_states_file_level_scope(client, indexed_impact_repo) -> None:
    _, headers, repo_id = indexed_impact_repo
    body = (
        await client.post(
            "/impact", json={"repo_id": repo_id, "file_path": "pkg/core.py"}, headers=headers
        )
    ).json()
    assert body["analysis_scope"] == "file_level"
    assert body["scope_note"] == SCOPE


@pytest.mark.asyncio
async def test_explanation_failure_keeps_dependents(client, indexed_impact_repo, providers) -> None:
    _, headers, repo_id = indexed_impact_repo

    class Broken:
        def generate_turn(self, *_a, **_k):
            raise RuntimeError("model down")

    providers.generation = Broken()
    body = (
        await client.post(
            "/impact", json={"repo_id": repo_id, "file_path": "pkg/core.py"}, headers=headers
        )
    ).json()
    assert body["explanation"] is None
    assert body["explanation_available"] is False
    assert body["explanation_unavailable_reason"] == "model_error"
    assert [d["file_path"] for d in body["dependents"]] == ["pkg/service.py", "app.py"]


@pytest.mark.asyncio
async def test_overloaded_model_reports_model_unavailable(
    client, indexed_impact_repo, providers
) -> None:
    from app.agent.loop import AnswerUnavailable

    _, headers, repo_id = indexed_impact_repo

    class Overloaded:
        def generate_turn(self, *_a, **_k):
            raise AnswerUnavailable("503")

    providers.generation = Overloaded()
    body = (
        await client.post(
            "/impact", json={"repo_id": repo_id, "file_path": "pkg/core.py"}, headers=headers
        )
    ).json()
    assert body["explanation_available"] is False
    assert body["explanation_unavailable_reason"] == "model_unavailable"
    assert [d["file_path"] for d in body["dependents"]] == ["pkg/service.py", "app.py"]


@pytest.mark.asyncio
async def test_foreign_repo_is_not_available(
    client, indexed_impact_repo, seed_users, session_for
) -> None:
    _, _ = seed_users[0], seed_users[1]
    _, _, repo_id = indexed_impact_repo
    resp = await client.post(
        "/impact",
        json={"repo_id": repo_id, "file_path": "pkg/core.py"},
        headers=session_for(seed_users[1]),
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "repo_not_available"
