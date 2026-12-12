"""MCP adapter credentials: stored token reuse, one fresh sign-in after revocation, explicit tokens are
never replaced, and the credential file is owner-only (no database needed)."""

import httpx
import pytest

from app.mcp import browser_auth, credentials
from app.mcp.client import TOKEN_MESSAGE, RepoMindClient, ToolFailure

BASE = "http://api.test"
OLD = "rmpat_OLDVALUE"
NEW = "rmpat_NEWVALUE"
ANSWER = {"answer": "a", "citations": [], "confidence": "low"}


@pytest.fixture(autouse=True)
def _isolated_credentials(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("REPOMIND_CREDENTIALS_FILE", str(tmp_path / "credentials.json"))


def _server(accepted: set[str], seen: list[str]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization", "")
        seen.append(auth)
        if auth.removeprefix("Bearer ") in accepted:
            return httpx.Response(200, json=ANSWER)
        return httpx.Response(401, json={"error": "unauthenticated", "message": "x"})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=BASE)


def _ask(client: RepoMindClient):
    return client.ask("00000000-0000-0000-0000-000000000000", "q")


def test_credentials_file_is_owner_only_and_scoped_to_the_backend() -> None:
    credentials.save(BASE, OLD)
    path = credentials.credentials_path()
    assert path.stat().st_mode & 0o777 == 0o600
    assert credentials.load(BASE) == OLD
    assert credentials.load("http://other.example") is None


@pytest.mark.asyncio
async def test_stored_token_is_used_without_signing_in(monkeypatch: pytest.MonkeyPatch) -> None:
    credentials.save(BASE, OLD)

    def no_sign_in(_base_url: str) -> str:
        raise AssertionError("sign-in must not run when a stored token works")

    monkeypatch.setattr(browser_auth, "sign_in", no_sign_in)
    seen: list[str] = []
    client = RepoMindClient(BASE, credentials.load(BASE), http=_server({OLD}, seen), managed=True)
    assert (await _ask(client)) == ANSWER
    assert seen == [f"Bearer {OLD}"]


@pytest.mark.asyncio
async def test_revoked_stored_token_triggers_one_fresh_sign_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    credentials.save(BASE, OLD)
    calls: list[str] = []

    def fake_sign_in(base_url: str) -> str:
        calls.append(base_url)
        return NEW

    monkeypatch.setattr(browser_auth, "sign_in", fake_sign_in)
    seen: list[str] = []
    client = RepoMindClient(BASE, OLD, http=_server({NEW}, seen), managed=True)

    assert (await _ask(client)) == ANSWER
    assert calls == [BASE]
    assert seen == [f"Bearer {OLD}", f"Bearer {NEW}"]
    assert credentials.load(BASE) == NEW


@pytest.mark.asyncio
async def test_explicit_token_is_never_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_sign_in(_base_url: str) -> str:
        raise AssertionError("an explicit token must not trigger sign-in")

    monkeypatch.setattr(browser_auth, "sign_in", no_sign_in)
    client = RepoMindClient(BASE, OLD, http=_server({NEW}, []))
    with pytest.raises(ToolFailure) as excinfo:
        await _ask(client)
    assert str(excinfo.value) == TOKEN_MESSAGE
    assert OLD not in str(excinfo.value)


@pytest.mark.asyncio
async def test_failed_sign_in_is_a_tool_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def timed_out(_base_url: str) -> str:
        raise browser_auth.SignInError("RepoMind sign-in timed out. Try again.")

    monkeypatch.setattr(browser_auth, "sign_in", timed_out)
    client = RepoMindClient(BASE, None, http=_server({NEW}, []), managed=True)
    with pytest.raises(ToolFailure) as excinfo:
        await _ask(client)
    assert str(excinfo.value) == "RepoMind sign-in timed out. Try again."
    assert credentials.load(BASE) is None


def test_sign_in_receives_the_loopback_callback_and_exchanges_the_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Drive the real loopback listener. The fake browser follows the login URL's callback and state."""
    import threading
    from urllib.parse import parse_qs, urlparse

    def fake_browser(url: str) -> None:
        query = parse_qs(urlparse(url).query)
        callback, state = query["callback"][0], query["state"][0]
        assert url.startswith(f"{BASE}/auth/mcp/login?")
        assert callback.startswith("http://127.0.0.1:") and callback.endswith("/callback")
        threading.Thread(target=lambda: httpx.get(f"{callback}?code=LOGIN&state={state}")).start()

    def fake_exchange(url: str, json: dict, timeout: float) -> httpx.Response:
        assert url == f"{BASE}/auth/mcp/exchange"
        assert json == {"code": "LOGIN"}
        return httpx.Response(200, json={"token": NEW}, request=httpx.Request("POST", url))

    monkeypatch.setattr(browser_auth, "_open_browser", fake_browser)
    monkeypatch.setattr(browser_auth.httpx, "post", fake_exchange)
    assert browser_auth.sign_in(BASE) == NEW


def test_callback_with_the_wrong_state_is_not_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    import threading
    from urllib.parse import parse_qs, urlparse

    def wrong_state_browser(url: str) -> None:
        callback = parse_qs(urlparse(url).query)["callback"][0]
        threading.Thread(target=lambda: httpx.get(f"{callback}?code=LOGIN&state=forged")).start()

    monkeypatch.setattr(browser_auth, "_open_browser", wrong_state_browser)
    monkeypatch.setattr(browser_auth, "SIGN_IN_TIMEOUT_SECONDS", 1)
    with pytest.raises(browser_auth.SignInError, match="timed out"):
        browser_auth.sign_in(BASE)
