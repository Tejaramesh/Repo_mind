"""Unauthenticated visibility check (T084). Public means 200; a missing or private repo is 404.

Both 404 cases map to NOT_PUBLIC, so the check never reveals whether a private repository exists.
No credentials are sent (constitution II).
"""

import httpx

from app.github.client import Visibility

GITHUB_API = "https://api.github.com"


class HttpxVisibilityChecker:
    def __init__(self, http: httpx.Client | None = None, base_url: str = GITHUB_API) -> None:
        self._http = http or httpx.Client(timeout=15.0)
        self._base_url = base_url

    def check(self, owner: str, name: str) -> Visibility:
        try:
            response = self._http.get(
                f"{self._base_url}/repos/{owner}/{name}",
                headers={"Accept": "application/vnd.github+json"},
            )
        except httpx.HTTPError:
            return Visibility.UNAVAILABLE
        if response.status_code == 200:
            return Visibility.PUBLIC
        if response.status_code == 404:
            return Visibility.NOT_PUBLIC
        return Visibility.UNAVAILABLE
