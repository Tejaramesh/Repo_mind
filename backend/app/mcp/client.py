"""REST client for the MCP adapter (T128). Sends the PAT as a Bearer token on every call.

Error text is mapped from REST error codes to the messages in contracts/mcp-tools.md. The token
value never appears in any message.
"""

import os
from typing import Any

import httpx

TOKEN_MESSAGE = "Token missing, invalid, or revoked. Create a new token in the RepoMind web app."
NOT_AVAILABLE = "This repository is not available to you."
ANSWER_UNAVAILABLE = "RepoMind could not produce an answer. Try again."


class ToolFailure(Exception):
    """A tool error. `code` is the REST error code, or None for adapter-side failures."""

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


def _failure_message(response: httpx.Response) -> tuple[str, str | None]:
    try:
        code = response.json().get("error")
    except ValueError:
        code = None
    if code == "unauthenticated":
        return TOKEN_MESSAGE, code
    if code == "repo_not_available":
        return NOT_AVAILABLE, code
    if code == "repo_not_ready":
        status = response.json().get("status", "unknown")
        return f"Indexing is not finished (status: {status}).", code
    if code == "rate_limited":
        return f"Too many questions. Wait {response.headers.get('Retry-After', '?')} seconds.", code
    if code == "answer_unavailable":
        return ANSWER_UNAVAILABLE, code
    if code == "file_not_in_index":
        return "This file is not in the index.", code
    return f"RepoMind request failed (HTTP {response.status_code}).", code


class RepoMindClient:
    def __init__(self, base_url: str, token: str, http: httpx.AsyncClient | None = None) -> None:
        self._token = token
        self._http = http or httpx.AsyncClient(base_url=base_url, timeout=120.0)

    @classmethod
    def from_env(cls) -> "RepoMindClient":
        base_url = os.environ.get("REPOMIND_API_BASE_URL", "")
        token = os.environ.get("REPOMIND_API_TOKEN", "")
        if not base_url or not token:
            raise ToolFailure(
                "REPOMIND_API_BASE_URL and REPOMIND_API_TOKEN must be set for the RepoMind server."
            )
        return cls(base_url, token)

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._http.post(
                path, json=body, headers={"Authorization": f"Bearer {self._token}"}
            )
        except httpx.HTTPError as exc:
            raise ToolFailure("RepoMind is not reachable. Try again.") from exc
        if response.status_code >= 400:
            message, code = _failure_message(response)
            raise ToolFailure(message, code)
        return response.json()

    async def ask(self, repo_id: str, question: str) -> dict[str, Any]:
        return await self._post("/ask", {"repo_id": repo_id, "question": question})

    async def impact(self, repo_id: str, file_path: str) -> dict[str, Any]:
        return await self._post("/impact", {"repo_id": repo_id, "file_path": file_path})

    async def aclose(self) -> None:
        await self._http.aclose()
