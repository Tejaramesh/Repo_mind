"""HttpxVisibilityChecker maps GitHub responses to Visibility without sending credentials (T084)."""

import httpx
import pytest

from app.github.client import Visibility
from app.github.visibility import HttpxVisibilityChecker


def _checker(status: int | None = None, error: Exception | None = None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if error is not None:
            raise error
        return httpx.Response(status)

    return HttpxVisibilityChecker(http=httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (200, Visibility.PUBLIC),
        (404, Visibility.NOT_PUBLIC),  # missing and private look the same (R7)
        (403, Visibility.UNAVAILABLE),  # rate limited or blocked
        (429, Visibility.UNAVAILABLE),
        (500, Visibility.UNAVAILABLE),
    ],
)
def test_status_maps_to_visibility(status, expected) -> None:
    assert _checker(status=status).check("acme", "tool") is expected


def test_network_failure_is_unavailable() -> None:
    assert (
        _checker(error=httpx.ConnectError("down")).check("acme", "tool") is Visibility.UNAVAILABLE
    )


def test_no_credentials_are_sent() -> None:
    seen: list[httpx.Request] = []
    _checker(status=200, seen=seen).check("acme", "tool")
    assert "authorization" not in seen[0].headers
    assert seen[0].url.path == "/repos/acme/tool"


def test_production_providers_refuse_to_start_without_keys(monkeypatch) -> None:
    from app import providers
    from app.config import get_settings

    monkeypatch.setenv("VOYAGE_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
            providers.build_production_providers()
    finally:
        get_settings.cache_clear()
