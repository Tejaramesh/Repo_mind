"""Local credential for the MCP adapter: one personal access token per backend, readable by the owner only."""

import json
import os
from pathlib import Path


def credentials_path() -> Path:
    override = os.environ.get("REPOMIND_CREDENTIALS_FILE", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".config" / "repomind" / "credentials.json"


def load(base_url: str) -> str | None:
    """Return the stored token for this backend, or None if there is none."""
    try:
        data = json.loads(credentials_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("base_url") != base_url.rstrip("/"):
        return None
    token = data.get("token")
    return token if isinstance(token, str) and token else None


def save(base_url: str, token: str) -> None:
    path = credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"base_url": base_url.rstrip("/"), "token": token}, handle)
    os.chmod(path, 0o600)


def delete() -> None:
    try:
        credentials_path().unlink()
    except FileNotFoundError:
        pass
