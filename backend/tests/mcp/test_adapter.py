"""MCP adapter boundaries and error handling (T124)."""

import ast
import re
import uuid
from pathlib import Path

import httpx
import pytest

import app.mcp as mcp_pkg
from app.mcp import server as mcp_server
from app.mcp.client import NOT_AVAILABLE, TOKEN_MESSAGE, RepoMindClient, ToolFailure
from tests.helpers import ingest, make_public, run_worker

FORBIDDEN_IMPORTS = (
    "app.retrieval",
    "app.ingestion",
    "app.db",
    "app.llm",
    "app.github",
    "app.services",
    "app.impact",
    "app.jobs",
    "app.auth",
    "app.config",
    "app.observability",
    "app.api",
)
FORBIDDEN_KEY_NAMES = re.compile(r"API_KEY|DATABASE|VOYAGE|GEMINI|GOOGLE|ANTHROPIC|OPENROUTER")
PKG_DIR = Path(mcp_pkg.__file__).parent


def _imported_modules(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_adapter_imports_no_retrieval_ingestion_or_database_code() -> None:
    for path in PKG_DIR.glob("*.py"):
        for name in _imported_modules(path):
            for forbidden in FORBIDDEN_IMPORTS:
                assert not (name == forbidden or name.startswith(forbidden + ".")), (
                    f"{path.name} imports {name}"
                )


def test_adapter_reads_no_model_or_database_key_variables() -> None:
    for path in PKG_DIR.glob("*.py"):
        assert not FORBIDDEN_KEY_NAMES.search(path.read_text(encoding="utf-8")), path.name


async def test_server_exposes_only_the_two_tools() -> None:
    # No ingest or delete tool exists, so a private or missing URL cannot be submitted via MCP.
    server = mcp_server.make_server(RepoMindClient("http://testserver", "rmpat_unused"))
    names = {t.name for t in await server.list_tools()}
    assert names == {"ask_repo", "analyze_impact"}


def _recording_client(status: int, body: dict, seen: list[httpx.Request]) -> RepoMindClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://api.test")
    return RepoMindClient("http://api.test", "rmpat_SECRETVALUE123", http=http)


@pytest.mark.asyncio
async def test_pat_is_sent_as_bearer_on_every_call() -> None:
    seen: list[httpx.Request] = []
    client = _recording_client(200, {"answer": "a", "citations": [], "confidence": "low"}, seen)
    await client.ask(str(uuid.uuid4()), "q")
    assert seen[0].headers["authorization"] == "Bearer rmpat_SECRETVALUE123"
    assert seen[0].url.path == "/ask"


@pytest.mark.asyncio
async def test_missing_or_revoked_token_message_never_echoes_the_token() -> None:
    seen: list[httpx.Request] = []
    client = _recording_client(401, {"error": "unauthenticated", "message": "x"}, seen)
    with pytest.raises(ToolFailure) as excinfo:
        await client.ask(str(uuid.uuid4()), "q")
    assert str(excinfo.value) == TOKEN_MESSAGE
    assert "rmpat_" not in str(excinfo.value)
    assert excinfo.value.code == "unauthenticated"


@pytest.mark.asyncio
async def test_revoked_token_through_the_real_app_gets_the_token_message(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    session = session_for(owner_a)
    created = (await client.post("/tokens", json={"label": "mcp"}, headers=session)).json()
    await client.delete(f"/tokens/{created['id']}", headers=session)

    rest = RepoMindClient(
        "http://testserver",
        created["token"],
        http=httpx.AsyncClient(transport=_asgi(client), base_url="http://testserver"),
    )
    with pytest.raises(ToolFailure) as excinfo:
        await rest.ask(str(uuid.uuid4()), "q")
    assert str(excinfo.value) == TOKEN_MESSAGE
    assert created["token"] not in str(excinfo.value)


@pytest.mark.asyncio
async def test_foreign_or_missing_repo_gets_the_web_app_refusal(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    run_worker(providers)
    created = (
        await client.post("/tokens", json={"label": "b"}, headers=session_for(owner_b))
    ).json()
    rest = RepoMindClient(
        "http://testserver",
        created["token"],
        http=httpx.AsyncClient(transport=_asgi(client), base_url="http://testserver"),
    )
    for target in (repo_id, str(uuid.uuid4())):
        with pytest.raises(ToolFailure) as excinfo:
            await rest.ask(target, "q")
        assert str(excinfo.value) == NOT_AVAILABLE
        assert excinfo.value.code == "repo_not_available"


def _asgi(client: httpx.AsyncClient) -> httpx.AsyncBaseTransport:
    """Reuse the test app transport so the adapter calls the same in-process routes."""
    return client._transport  # noqa: SLF001  (ASGITransport from conftest)
