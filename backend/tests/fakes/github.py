"""Fakes for the GitHub visibility check and the clone step (T046). Nothing touches the network."""

import shutil
from pathlib import Path

from app.github.client import Visibility

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class FakeVisibilityChecker:
    """Unknown repositories are NOT_PUBLIC, matching how a missing repository looks to the app."""

    def __init__(self, outcomes: dict[str, Visibility] | None = None) -> None:
        self._outcomes = {k.lower(): v for k, v in (outcomes or {}).items()}
        self.calls: list[str] = []

    def set(self, owner: str, name: str, outcome: Visibility) -> None:
        self._outcomes[f"{owner}/{name}".lower()] = outcome

    def check(self, owner: str, name: str) -> Visibility:
        key = f"{owner}/{name}".lower()
        self.calls.append(key)
        return self._outcomes.get(key, Visibility.NOT_PUBLIC)


class FakeCloner:
    """Copies a fixture directory into the destination. Never touches the network."""

    def __init__(self, source: Path | None = None) -> None:
        self.source = source or (FIXTURES / "small_repo")
        self.calls: list[str] = []
        self.fail_with: Exception | None = None
        self.destinations: list[str] = []

    def clone(self, url: str, destination: str) -> None:
        self.calls.append(url)
        self.destinations.append(destination)
        if self.fail_with is not None:
            raise self.fail_with
        shutil.copytree(self.source, destination, dirs_exist_ok=True)
