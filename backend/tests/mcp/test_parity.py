"""MCP tools and REST return the same answer, citations, confidence, and fallback (T125, SC-011)."""

import json

import httpx
import pytest

from app.github.client import Visibility
from app.mcp import format as fmt
from app.mcp import server as mcp_server
from app.mcp.client import RepoMindClient
from app.services import qa_service
from tests.fakes.github import FIXTURES, FakeCloner
from tests.helpers import ingest, make_public, run_worker


def _text(result) -> str:
    """FastMCP returns content blocks (or a (content, structured) pair); extract the text."""
    blocks = result[0] if isinstance(result, tuple) else result
    return "".join(b.text for b in blocks)


def _mcp(app, token: str):
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
    return mcp_server.make_server(RepoMindClient("http://testserver", token, http=http))


@pytest.mark.asyncio
async def test_ask_matches_rest_answer_citations_and_confidence(
    client, app, providers, seed_users, session_for, pat_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    monkeypatch.setattr(qa_service, "thresholds", lambda: (-1.0, 0.0))
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)

    reply = json.dumps({"answer": "It loads config.", "citations": [{"chunk_index": 0}]})
    providers.generation.script(reply, reply)

    rest = await client.post(
        "/ask",
        json={"repo_id": repo_id, "question": "How is config loaded?"},
        headers=session_for(owner_a),
    )
    assert rest.status_code == 200
    rest_body = rest.json()
    assert rest_body["citations"], "the scripted answer should cite a chunk"

    mcp = _mcp(app, pat_for(owner_a)["Authorization"].removeprefix("Bearer "))
    text = _text(
        await mcp.call_tool("ask_repo", {"question": "How is config loaded?", "repo_id": repo_id})
    )
    assert text == fmt.format_answer(rest_body)
    assert f"Confidence: {rest_body['confidence']}" in text


@pytest.mark.asyncio
async def test_fallback_matches_rest_fallback(
    client, app, providers, seed_users, session_for, pat_for, monkeypatch
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    # An unreachable minimum score forces the fallback path without a model call.
    monkeypatch.setattr(qa_service, "thresholds", lambda: (1.0, 1.0))
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)

    rest = await client.post(
        "/ask", json={"repo_id": repo_id, "question": "anything"}, headers=session_for(owner_a)
    )
    assert rest.json()["answer"] == fmt.FALLBACK
    assert rest.json()["citations"] == []

    mcp = _mcp(app, pat_for(owner_a)["Authorization"].removeprefix("Bearer "))
    text = _text(await mcp.call_tool("ask_repo", {"question": "anything", "repo_id": repo_id}))
    assert text == fmt.FALLBACK


@pytest.mark.asyncio
async def test_impact_matches_rest_dependents_and_explanation(
    client, app, providers, seed_users, session_for, pat_for
) -> None:
    owner_a, _ = seed_users
    providers.visibility.set("acme", "impact-repo", Visibility.PUBLIC)
    providers.cloner = FakeCloner(source=FIXTURES / "impact_repo")
    repo_id = (
        await ingest(client, session_for(owner_a), url="https://github.com/acme/impact-repo")
    ).json()["repo_id"]
    run_worker(providers)
    explanation = "The core module is used by the service."
    providers.generation.script(explanation, explanation)  # one call per surface

    rest = await client.post(
        "/impact",
        json={"repo_id": repo_id, "file_path": "pkg/core.py"},
        headers=session_for(owner_a),
    )
    assert rest.status_code == 200
    rest_body = rest.json()
    assert rest_body["dependents"], "pkg/core.py has dependents in the fixture"

    mcp = _mcp(app, pat_for(owner_a)["Authorization"].removeprefix("Bearer "))
    text = _text(
        await mcp.call_tool("analyze_impact", {"file_path": "pkg/core.py", "repo_id": repo_id})
    )
    assert text == fmt.format_impact(rest_body)
    assert "Explanation:\nThe core module" in text
