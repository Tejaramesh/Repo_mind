"""Browser sign-in for the MCP adapter. Creates a personal access token without the web app.

The adapter listens on 127.0.0.1 on a free port and opens RepoMind's GitHub sign-in in the browser.
When sign-in finishes, the backend redirects the browser to that loopback address with a single-use
login code. The adapter exchanges the code for a token. Standard library and httpx only.
"""

import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from subprocess import DEVNULL
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

SIGN_IN_TIMEOUT_SECONDS = 300
FAILED = "RepoMind sign-in did not complete. Try again."
DONE_PAGE = b"<html><body><p>RepoMind is connected. You can close this tab.</p></body></html>"


class SignInError(Exception):
    """Sign-in did not complete. The message never includes a token or a login code."""


def _open_browser(url: str) -> None:
    # The stdio server writes MCP messages to stdout, so the browser helper gets its own process
    # with all output discarded.
    subprocess.Popen(  # noqa: S603 (fixed argv; the URL is built here from our own base URL)
        [sys.executable, "-c", "import sys, webbrowser; webbrowser.open(sys.argv[1])", url],
        stdin=DEVNULL,
        stdout=DEVNULL,
        stderr=DEVNULL,
        start_new_session=True,
    )


def sign_in(base_url: str) -> str:
    """Run the browser flow and return a new personal access token. Blocks until done or timed out."""
    base = base_url.rstrip("/")
    state = secrets.token_urlsafe(16)
    received: dict[str, str] = {}
    arrived = threading.Event()

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (http.server naming)
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            accepted = (
                parsed.path == "/callback"
                and query.get("state") == [state]
                and bool(query.get("code", [""])[0])
            )
            if accepted:
                body = DONE_PAGE
                self.send_response(200)
            else:
                body = b"Sign-in callback was not recognised."
                self.send_response(400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            if accepted:
                received["code"] = query["code"][0]
                arrived.set()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return  # keep request lines off the terminal

    server = HTTPServer(("127.0.0.1", 0), Callback)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        login_url = f"{base}/auth/mcp/login?" + urlencode(
            {"callback": f"http://127.0.0.1:{port}/callback", "state": state}
        )
        print(
            f"RepoMind sign-in: open this URL if no browser appeared:\n{login_url}", file=sys.stderr
        )
        _open_browser(login_url)
        if not arrived.wait(SIGN_IN_TIMEOUT_SECONDS):
            raise SignInError("RepoMind sign-in timed out. Try again.")
    finally:
        server.shutdown()
        server.server_close()

    try:
        response = httpx.post(
            f"{base}/auth/mcp/exchange", json={"code": received["code"]}, timeout=10.0
        )
        token = response.json().get("token") if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError) as exc:
        raise SignInError(FAILED) from exc
    if not token:
        raise SignInError(FAILED)
    return token
