"""Shallow clone into a temporary directory, removed in finally (T065, FR-018).

The clone uses no credentials: GIT_TERMINAL_PROMPT=0 and an empty credential helper.
"""

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol


class Cloner(Protocol):
    def clone(self, url: str, destination: str) -> None:
        """Clone url into destination. Must not use credentials."""
        ...


class GitCloner:
    """Real cloner: GitPython, depth 1, no tags, single branch, no submodules."""

    def clone(self, url: str, destination: str) -> None:
        from git import Repo

        # Git config comes from the environment, not "-c": GitPython rejects -c unless unsafe
        # options are allowed. The helper is emptied so no stored credentials are ever used.
        env = {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "credential.helper",
            "GIT_CONFIG_VALUE_0": "",
        }
        Repo.clone_from(
            url,
            destination,
            depth=1,
            no_tags=True,
            single_branch=True,
            multi_options=["--no-recurse-submodules"],
            env=env,
        )


@contextmanager
def clone_to_tempdir(cloner: Cloner, url: str) -> Iterator[Path]:
    """Yield the clone path. The directory is deleted when the block exits, on success or failure."""
    root = Path(tempfile.mkdtemp(prefix="repomind-clone-"))
    try:
        cloner.clone(url, str(root))
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)
