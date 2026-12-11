"""Logs carry only allowlisted fields; exception messages are never logged (T098, research R21, FR-013)."""

import json
import logging

from app.observability.logging import ALLOWED_FIELDS, log_event, log_exception


def test_only_allowlisted_fields_are_emitted(caplog) -> None:
    caplog.set_level(logging.INFO, logger="repomind")
    record = log_event(
        "ingest_job", outcome="done", owner_hash="abc", repo_id="r1", usage={"embedding_tokens": 9}
    )
    assert set(record) == set(ALLOWED_FIELDS)
    emitted = json.loads(caplog.records[-1].getMessage())
    assert set(emitted) == set(ALLOWED_FIELDS)
    assert emitted["embedding_tokens"] == 9


def test_exception_message_is_never_logged(caplog) -> None:
    caplog.set_level(logging.INFO, logger="repomind")
    secret_text = "API key sk_live_do_not_log_this"
    log_exception("ingest_job", ValueError(secret_text), owner_hash="abc")
    assert secret_text not in caplog.text
    emitted = json.loads(caplog.records[-1].getMessage())
    assert emitted["reason"] == "ValueError"


def test_unknown_fields_cannot_be_passed_through() -> None:
    import inspect

    params = set(inspect.signature(log_event).parameters) - {"event"}
    assert "content" not in params
    assert "text" not in params
    assert "message" not in params
