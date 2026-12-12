"""REST client for the MCP adapter (T128). Sends the PAT as a Bearer token on every call.

Error text is mapped from REST error codes to the messages in contracts/mcp-tools.md. The token
value never appears in any message.

Token sources, in order: REPOMIND_API_TOKEN if set; otherwise the credential file from an earlier
browser sign-in; otherwise a browser sign-in on the first tool call. A token from the credential file
is replaced by a fresh sign-in when the server rejects it. A token set in the environment is never
replaced, so a revoked one reports TOKEN_MESSAGE.
"""

import asyncio
import os
from typing import Any

import httpx

from app.mcp import browser_auth, credentials

DEFAULT_BASE_URL = "http://localhost:8000"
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


def _env_value(name: str) -> str:
    """Return the variable's value, or "" if unset or still a literal `${NAME}` placeholder.

    Claude Code leaves `${NAME}` unexpanded in .mcp.json when NAME is not set in the environment
    Claude Code was launched from. Treating the placeholder as unset avoids sending a literal
    "${REPOMIND_API_TOKEN}" as the Bearer token.
    """
    value = os.environ.get(name, "").strip()
    if value.startswith("${") and value.endswith("}"):
        return ""
    return value


class RepoMindClient:
    def __init__(
        self,
        base_url: str,
        token: str | None,
        http: httpx.AsyncClient | None = None,
        managed: bool = False,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        # managed: the adapter owns this credential, so it may sign in again on its own.
        self._managed = managed
        self._sign_in_lock = asyncio.Lock()
        self._http = http or httpx.AsyncClient(base_url=self._base_url, timeout=120.0)

    @classmethod
    def from_env(cls) -> "RepoMindClient":
        base_url = _env_value("REPOMIND_API_BASE_URL") or DEFAULT_BASE_URL
        explicit = _env_value("REPOMIND_API_TOKEN")
        if explicit:
            return cls(base_url, explicit)
        return cls(base_url, credentials.load(base_url), managed=True)

    async def _browser_sign_in(self) -> str:
        try:
            token = await asyncio.to_thread(browser_auth.sign_in, self._base_url)
        except browser_auth.SignInError as exc:
            raise ToolFailure(str(exc)) from exc
        credentials.save(self._base_url, token)
        return token

    async def _current_token(self) -> str:
        if self._token is not None:
            return self._token
        if not self._managed:
            raise ToolFailure(TOKEN_MESSAGE, "unauthenticated")
        async with self._sign_in_lock:
            if self._token is None:
                self._token = await self._browser_sign_in()
        return self._token

    async def _send(self, path: str, body: dict[str, Any], token: str) -> httpx.Response:
        try:
            return await self._http.post(
                path, json=body, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx.HTTPError as exc:
            raise ToolFailure("RepoMind is not reachable. Try again.") from exc

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = await self._send(path, body, await self._current_token())
        if response.status_code == 401 and self._managed:
            # The stored token was revoked or is invalid. Discard it and sign in once more.
            credentials.delete()
            self._token = None
            response = await self._send(path, body, await self._current_token())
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
