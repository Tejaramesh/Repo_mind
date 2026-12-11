"""Planted secrets exclude the file; the value appears nowhere in output (T096, US4 scenario 2, SC-009)."""

import logging

import pytest

from app.db import access
from app.ingestion.pipeline import run_job
from app.ingestion.secrets import scan_text
from app.main import Providers
from tests.fakes.embeddings import FakeEmbeddingClient
from tests.fakes.generation import FakeGenerationClient
from tests.fakes.github import FakeCloner, FakeVisibilityChecker

PLANTED = "sk_test_FAKE0000000000000000000000000000"


def test_planted_key_is_detected_in_python() -> None:
    assert scan_text(f'API_KEY = "{PLANTED}"\n')


def test_ordinary_code_is_not_flagged() -> None:
    assert scan_text("def greet(name):\n    return f'hello {name}'\n") == set()


def test_detection_result_holds_plugin_names_not_values() -> None:
    hits = scan_text(f'API_KEY = "{PLANTED}"\n')
    assert all(PLANTED not in name for name in hits)


def test_quoted_values_in_json_and_yaml_are_scanned() -> None:
    assert scan_text(f'{{"api_key": "{PLANTED}"}}\n')
    assert scan_text(f'api_key: "{PLANTED}"\n')


@pytest.mark.xfail(
    strict=True,
    reason="Known gap (spike S4): the precision plugin set needs quoted values; unquoted YAML/Markdown "
    "values are missed. Closing it needs a tuned entropy rule.",
)
def test_unquoted_yaml_value_is_detected() -> None:
    assert scan_text(f"api_key: {PLANTED}\n")


def test_fixture_repo_excludes_planted_key_and_credential_file(seed_users, caplog) -> None:
    owner_a, _ = seed_users
    caplog.set_level(logging.DEBUG)
    cloner = FakeCloner()
    providers = Providers(
        embedding=FakeEmbeddingClient(),
        generation=FakeGenerationClient(),
        visibility=FakeVisibilityChecker(),
        cloner=cloner,
    )
    repo_id = access.create_repository(
        owner_a, "acme/small-repo", "acme", "small-repo", "https://github.com/acme/small-repo"
    )
    job_id = access.create_job(owner_a, repo_id)
    outcome = run_job({"job_id": job_id, "owner_id": owner_a, "repo_id": repo_id}, providers)

    assert outcome.status == "done"
    job = access.get_job(owner_a, job_id)
    skipped = {(s["file_path"], s["reason"]) for s in job["summary"]["skipped"]}
    assert ("app/config.py", "secret_detected") in skipped
    assert (".env", "credential_filename") in skipped
    assert PLANTED not in str(job["summary"])
    assert PLANTED not in caplog.text
    assert PLANTED not in str(job["usage"])
