"""Repository URL parsing (T059). Only https://github.com/{owner}/{name} is accepted."""

import re
from dataclasses import dataclass

_OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
_NAME = r"[A-Za-z0-9._-]{1,100}"
_URL_RE = re.compile(rf"^https://github\.com/({_OWNER})/({_NAME})$")


class InvalidUrl(Exception):
    """The URL is not a github.com repository URL. Maps to 400 invalid_url."""


@dataclass(frozen=True)
class ParsedRepo:
    owner: str
    name: str
    repo_key: str
    source_url: str


def parse_github_url(url: str) -> ParsedRepo:
    candidate = (url or "").strip().rstrip("/")
    if candidate.endswith(".git"):
        candidate = candidate[: -len(".git")]
    match = _URL_RE.match(candidate)
    if match is None or match.group(2) in (".", ".."):
        raise InvalidUrl("invalid_url")
    owner, name = match.group(1), match.group(2)
    return ParsedRepo(
        owner=owner,
        name=name,
        repo_key=f"{owner}/{name}".lower(),
        source_url=f"https://github.com/{owner}/{name}",
    )
