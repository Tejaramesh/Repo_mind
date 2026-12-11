"""Shared refusal for private and missing repositories (T085, FR-005).

Every path that refuses a repository uses this one body, so private and missing repositories cannot be
told apart (constitution II).
"""

from app.api.errors import ApiError

REPO_NOT_PUBLIC_MESSAGE = (
    "This repository is not available. RepoMind only indexes public repositories."
)


def repo_not_public() -> ApiError:
    return ApiError(404, "repo_not_public", REPO_NOT_PUBLIC_MESSAGE)


def repo_not_available() -> ApiError:
    return ApiError(404, "repo_not_available", "This repository is not available to you.")
