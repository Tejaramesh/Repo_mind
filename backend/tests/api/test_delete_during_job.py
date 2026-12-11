"""Deleting while a job runs cancels the publish; the job ends failed; no rows remain (T103)."""

from app.db import access
from app.ingestion.pipeline import run_job
from app.main import Providers
from tests.fakes.embeddings import FakeEmbeddingClient
from tests.fakes.generation import FakeGenerationClient
from tests.fakes.github import FakeCloner, FakeVisibilityChecker


def test_delete_during_run_aborts_publish_and_leaves_nothing(seed_users) -> None:
    owner_a, _ = seed_users
    repo_id = access.create_repository(
        owner_a, "acme/small-repo", "acme", "small-repo", "https://github.com/acme/small-repo"
    )
    job_id = access.create_job(owner_a, repo_id)

    class DeleteMidRun(FakeEmbeddingClient):
        """Simulates a user deleting the repository while the worker is embedding."""

        def embed_documents(self, texts):
            access.delete_repository_transaction(owner_a, repo_id)
            return super().embed_documents(texts)

    providers = Providers(
        embedding=DeleteMidRun(),
        generation=FakeGenerationClient(),
        visibility=FakeVisibilityChecker(),
        cloner=FakeCloner(),
    )
    outcome = run_job({"job_id": job_id, "owner_id": owner_a, "repo_id": repo_id}, providers)
    assert outcome.status == "failed"
    assert outcome.reason == "repo_deleted"
    assert access.get_repository(owner_a, repo_id) is None
    assert access.get_job(owner_a, job_id) is None
    assert access.search_chunks(owner_a, repo_id, [0.0] * 1024, k=8) == []
