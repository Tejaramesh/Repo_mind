"""MCP server tool errors and the not-in-index result (T126 follow-up).

Calls go through FastMCP's call_tool, so these tests cover the path a Claude Code session takes:
adapter error -> MCP tool error with the adapter's message, and no token in the text.
"""

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from app.mcp import format as fmt
from app.mcp import server as mcp_server
from app.mcp.client import TOKEN_MESSAGE, RepoMindClient

TOKEN = "rmpat_SECRETVALUE123"
REPO_ID = "00000000-0000-0000-0000-000000000000"


def _server(status: int, body: dict) -> object:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://api.test")
    return mcp_server.make_server(RepoMindClient("http://api.test", TOKEN, http=http))


@pytest.mark.asyncio
async def test_revoked_token_surfaces_as_tool_error_without_the_token() -> None:
    server = _server(401, {"error": "unauthenticated", "message": "x"})
    with pytest.raises(ToolError) as excinfo:
        await server.call_tool("ask_repo", {"question": "q", "repo_id": REPO_ID})
    assert TOKEN_MESSAGE in str(excinfo.value)
    assert TOKEN not in str(excinfo.value)
    assert "rmpat_" not in str(excinfo.value)


@pytest.mark.asyncio
async def test_repo_not_ready_surfaces_status_in_tool_error() -> None:
    server = _server(409, {"error": "repo_not_ready", "status": "indexing"})
    with pytest.raises(ToolError) as excinfo:
        await server.call_tool("ask_repo", {"question": "q", "repo_id": REPO_ID})
    assert "Indexing is not finished (status: indexing)." in str(excinfo.value)


@pytest.mark.asyncio
async def test_file_not_in_index_is_a_result_not_an_error() -> None:
    server = _server(404, {"error": "file_not_in_index"})
    result = await server.call_tool(
        "analyze_impact", {"file_path": "missing.py", "repo_id": REPO_ID}
    )
    blocks = result[0] if isinstance(result, tuple) else result
    assert "".join(b.text for b in blocks) == fmt.NOT_IN_INDEX


def test_unexpanded_placeholders_are_treated_as_unset(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    # Claude Code passes ${NAME} through literally when NAME is not set in its environment.
    # The server must still start: it falls back to the default URL and signs in on first use.
    monkeypatch.setenv("REPOMIND_API_BASE_URL", "${REPOMIND_API_BASE_URL}")
    monkeypatch.setenv("REPOMIND_API_TOKEN", "${REPOMIND_API_TOKEN}")
    monkeypatch.setenv("REPOMIND_CREDENTIALS_FILE", str(tmp_path / "missing.json"))
    client = RepoMindClient.from_env()
    assert client._token is None  # noqa: SLF001
    assert client._managed is True  # noqa: SLF001
    assert client._base_url == "http://localhost:8000"  # noqa: SLF001


def test_real_values_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPOMIND_API_BASE_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("REPOMIND_API_TOKEN", TOKEN)
    client = RepoMindClient.from_env()
    assert client._token == TOKEN  # noqa: SLF001
