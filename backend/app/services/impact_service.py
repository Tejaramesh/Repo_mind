"""Impact analysis (T121). Order: repo lookup, extension, index membership, graph walk, explanation."""

import uuid
from pathlib import PurePosixPath

from app.agent.tools import RepoTools
from app.api.deps import Principal
from app.api.errors import ApiError
from app.db import access
from app.impact.explain import explain
from app.impact.graph import bfs_dependents
from app.llm.fallback import with_fallback

SCOPE_NOTE = "This analysis is file-level. It does not assess individual functions or call graphs."


def analyze(principal: Principal, repo_id: uuid.UUID, file_path: str, providers) -> dict:
    repo = access.get_repository(principal.owner_id, repo_id)
    if repo is None:
        raise ApiError(404, "repo_not_available", "This repository is not available to you.")

    normalized = PurePosixPath(file_path.replace("\\", "/")).as_posix()
    base = {
        "repo_id": str(repo_id),
        "file_path": normalized,
        "analysis_scope": "file_level",
        "scope_note": SCOPE_NOTE,
    }
    if not access.file_is_indexed(principal.owner_id, repo_id, normalized):
        raise ApiError(404, "file_not_in_index", "This file is not in the index.")

    reverse: dict[str, list[str]] = {}
    for to_path, from_path in access.reverse_links(principal.owner_id, repo_id):
        reverse.setdefault(to_path, []).append(from_path)
    dependents = bfs_dependents(reverse, normalized)

    target_chunks = access.file_chunks(principal.owner_id, repo_id, normalized)
    dependent_texts = [
        (path, "\n".join(access.file_chunks(principal.owner_id, repo_id, path, limit=1)))
        for path, _depth in dependents[:20]
    ]
    tools = RepoTools(principal.owner_id, repo_id, providers.embedding)
    generation = with_fallback(providers.generation, providers.fallback)
    text, reason = explain(generation, normalized, target_chunks, dependent_texts, tools=tools)

    return {
        **base,
        "dependency_info": "available",
        "dependents": [{"file_path": p, "depth": d} for p, d in dependents],
        "explanation": text,
        "explanation_available": text is not None,
        "explanation_unavailable_reason": reason,
    }
