"""The temporary clone is removed on success and on failure (T066b, FR-018, SC-018)."""

from pathlib import Path

import pytest

from app.db import access
from app.ingestion.clone import clone_to_tempdir
from app.ingestion.pipeline import run_job
from app.main import Providers
from tests.fakes.embeddings import FakeEmbeddingClient
from tests.fakes.generation import FakeGenerationClient
from tests.fakes.github import FakeCloner, FakeVisibilityChecker


def test_directory_removed_after_success(tmp_path: Path) -> None:
    cloner = FakeCloner()
    with clone_to_tempdir(cloner, "https://github.com/acme/small-repo") as root:
        assert (root / "app" / "main.py").exists()
        seen = root
    assert not seen.exists()


def test_directory_removed_after_exception_in_body(tmp_path: Path) -> None:
    cloner = FakeCloner()
    seen: list[Path] = []
    with pytest.raises(RuntimeError):
        with clone_to_tempdir(cloner, "https://github.com/acme/small-repo") as root:
            seen.append(root)
            raise RuntimeError("chunking failed")
    assert seen and not seen[0].exists()


def test_directory_removed_after_clone_failure() -> None:
    cloner = FakeCloner()
    cloner.fail_with = OSError("network down")
    with pytest.raises(OSError):
        with clone_to_tempdir(cloner, "https://github.com/acme/small-repo"):
            pass
    assert cloner.destinations and not Path(cloner.destinations[0]).exists()


def test_job_removes_clone_after_injected_chunking_failure(seed_users, monkeypatch) -> None:
    owner_a, _ = seed_users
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
    import app.ingestion.pipeline as pipeline

    def boom(*_a, **_k):
        raise RuntimeError("chunker exploded")

    monkeypatch.setattr(pipeline, "chunk_file", boom)
    outcome = run_job({"job_id": job_id, "owner_id": owner_a, "repo_id": repo_id}, providers)
    assert outcome.status == "failed"
    assert outcome.reason == "internal_error"
    assert cloner.destinations and not Path(cloner.destinations[0]).exists()
