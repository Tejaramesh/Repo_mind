"""Shared helpers for API and worker tests."""

from app.github.client import Visibility
from app.jobs import worker

REPO_URL = "https://github.com/acme/small-repo"


def make_public(providers, owner: str = "acme", name: str = "small-repo") -> None:
    providers.visibility.set(owner, name, Visibility.PUBLIC)


def ingest(client, headers, url: str = REPO_URL, confirmed=True):
    body = {"url": url}
    if confirmed is not None:
        body["authorization_confirmed"] = confirmed
    return client.post("/ingest", json=body, headers=headers)


def run_worker(providers) -> bool:
    return worker.run_once(providers)
