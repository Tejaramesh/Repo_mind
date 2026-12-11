"""Session token signing and expiry (T032)."""

import pytest

from app.auth import sessions


def test_round_trip_returns_owner() -> None:
    token = sessions.issue_session("1001", now=1_000_000)
    assert sessions.verify_session(token, now=1_000_100) == "1001"


def test_expired_session_is_rejected() -> None:
    token = sessions.issue_session("1001", now=1_000_000)
    with pytest.raises(sessions.SessionInvalid):
        sessions.verify_session(token, now=1_000_000 + sessions.SESSION_TTL_SECONDS + 1)


def test_tampered_payload_is_rejected() -> None:
    token = sessions.issue_session("1001", now=1_000_000)
    payload, sig = token.split(".", 1)
    forged = sessions.issue_session("1002", now=1_000_000).split(".", 1)[0]
    with pytest.raises(sessions.SessionInvalid):
        sessions.verify_session(f"{forged}.{sig}", now=1_000_100)
