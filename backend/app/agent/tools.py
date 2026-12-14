"""Read-only repository tools for ask and impact (constitution V).

Every tool reads through app/db/access.py. The server fixes the owner and the repository when it builds
RepoTools, so the model supplies only search text and file paths, never identifiers. Tool results are
repository content, so they are wrapped in the same <<<DATA>>> delimiters as retrieved passages.
"""

import uuid
from pathlib import PurePosixPath
from typing import Any

from app.db import access
from app.impact.graph import bfs_dependents
from app.llm.generation import ToolCall, ToolDecl
from app.retrieval.search import Chunk

SEARCH_K = 5
READ_CHUNK_LIMIT = 6
DEPENDENT_LIMIT = 50
MAX_QUERY_CHARS = 500
MAX_PATH_CHARS = 300
TOOL_RESULT_CHARS = 6000
OVERVIEW_FILES = 200
OVERVIEW_MAX_FILES = 300
OVERVIEW_DOCS = 4
README_NAMES = frozenset({"readme", "readme.md", "readme.rst", "readme.txt", "readme.markdown"})
MANIFEST_NAMES = frozenset(
    {
        "package.json",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "cargo.toml",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "gemfile",
        "composer.json",
        "makefile",
    }
)

DECLARATIONS = (
    ToolDecl(
        name="search_code",
        description=(
            "Search the indexed repository for passages that match a query. Returns numbered "
            "passages with file paths and line ranges."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for, in plain words."}
            },
            "required": ["query"],
        },
    ),
    ToolDecl(
        name="read_file",
        description=(
            "Read the first indexed passages of one file, by its repository-relative path. Returns "
            "numbered passages with line ranges."
        ),
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path such as pkg/core.py."}
            },
            "required": ["file_path"],
        },
    ),
    ToolDecl(
        name="get_repo_overview",
        description=(
            "Describe the whole repository: its indexed file list, the opening of its README, and its "
            "package or build manifest. Use it for questions about what the project is, what technology "
            "it uses, or how it is set up."
        ),
        parameters={
            "type": "object",
            "properties": {
                "max_files": {
                    "type": "integer",
                    "description": "How many file paths to list, 1 to 300. Defaults to 200.",
                }
            },
        },
    ),
    ToolDecl(
        name="list_dependents",
        description=(
            "List the files that import the given file, directly or through other files, with the "
            "depth of each. File-level only."
        ),
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path such as pkg/core.py."}
            },
            "required": ["file_path"],
        },
    ),
)


class _BadArguments(Exception):
    pass


class Evidence:
    """The passages the model has seen, numbered for citations. Numbers are stable within one request."""

    def __init__(self, chunks: list[Chunk] | None = None) -> None:
        self._by_index: dict[int, Chunk] = {}
        self._by_span: dict[tuple[str, int, int], int] = {}
        self._next = 0
        for chunk in chunks or []:
            self._store(chunk)

    def _store(self, chunk: Chunk) -> None:
        self._by_index[chunk.index] = chunk
        self._by_span.setdefault((chunk.file_path, chunk.start_line, chunk.end_line), chunk.index)
        self._next = max(self._next, chunk.index + 1)

    def get(self, index: int) -> Chunk | None:
        return self._by_index.get(index)

    def add(self, rows: list[dict[str, Any]]) -> list[Chunk]:
        """Register rows from a tool. A passage already seen keeps its existing number."""
        out: list[Chunk] = []
        for row in rows:
            span = (row["file_path"], row["start_line"], row["end_line"])
            if span in self._by_span:
                out.append(self._by_index[self._by_span[span]])
                continue
            chunk = Chunk(
                index=self._next,
                file_path=row["file_path"],
                start_line=row["start_line"],
                end_line=row["end_line"],
                content=row["content"],
                score=float(row.get("score", 0.0)),
            )
            self._store(chunk)
            out.append(chunk)
        return out


def normalize_path(raw: str) -> str:
    return PurePosixPath(raw.replace("\\", "/")).as_posix()


def _passage_body(chunks: list[Chunk]) -> str:
    return "\n\n".join(
        f"[chunk {c.index}] {c.file_path}:{c.start_line}-{c.end_line}\n{c.content}" for c in chunks
    )


def _wrap(body: str) -> str:
    return "<<<DATA>>>\n" + body[:TOOL_RESULT_CHARS] + "\n<<<END DATA>>>"


def _passages(chunks: list[Chunk]) -> str:
    return _wrap(_passage_body(chunks))


class RepoTools:
    """Tool executor bound to one owner and one repository for one request."""

    def __init__(
        self,
        owner_id: str,
        repo_id: uuid.UUID,
        embedding,
        chunks: list[Chunk] | None = None,
    ) -> None:
        self._owner_id = owner_id
        self._repo_id = repo_id
        self._embedding = embedding
        self.evidence = Evidence(chunks)

    def declarations(self) -> list[ToolDecl]:
        return list(DECLARATIONS)

    def call(self, call: ToolCall) -> dict[str, Any]:
        handlers = {
            "search_code": self._search_code,
            "read_file": self._read_file,
            "list_dependents": self._list_dependents,
            "get_repo_overview": self._overview,
        }
        handler = handlers.get(call.name)
        if handler is None:
            return {"error": "unknown_tool"}
        try:
            return handler(call.args)
        except _BadArguments:
            return {"error": "invalid_arguments"}

    def _search_code(self, args: dict[str, Any]) -> dict[str, Any]:
        query = _text(args, "query", MAX_QUERY_CHARS)
        vector = self._embedding.embed_query(query)
        rows = access.search_chunks(self._owner_id, self._repo_id, vector, k=SEARCH_K)
        if not rows:
            return {"result": "No matching passages."}
        return {"result": _passages(self.evidence.add(rows))}

    def _read_file(self, args: dict[str, Any]) -> dict[str, Any]:
        path = normalize_path(_text(args, "file_path", MAX_PATH_CHARS))
        if not access.file_is_indexed(self._owner_id, self._repo_id, path):
            return {"error": "file_not_in_index"}
        rows = access.file_chunk_rows(self._owner_id, self._repo_id, path, limit=READ_CHUNK_LIMIT)
        return {"result": _passages(self.evidence.add(rows))}

    def _overview(self, args: dict[str, Any]) -> dict[str, Any]:
        limit = args.get("max_files", OVERVIEW_FILES)
        if not isinstance(limit, int) or isinstance(limit, bool):
            limit = OVERVIEW_FILES
        limit = max(1, min(limit, OVERVIEW_MAX_FILES))
        paths = access.indexed_paths(self._owner_id, self._repo_id, limit=OVERVIEW_MAX_FILES)
        docs = [
            p
            for p in paths
            if "/" not in p and (p.lower() in README_NAMES or p.lower() in MANIFEST_NAMES)
        ]
        rows: list[dict[str, Any]] = []
        for path in docs[:OVERVIEW_DOCS]:
            rows.extend(access.file_chunk_rows(self._owner_id, self._repo_id, path, limit=1))
        chunks = self.evidence.add(rows)
        listing = f"Indexed files: {len(paths)} shown up to {limit}\n" + "\n".join(paths[:limit])
        body = listing + ("\n\n" + _passage_body(chunks) if chunks else "")
        return {"result": _wrap(body)}

    def _list_dependents(self, args: dict[str, Any]) -> dict[str, Any]:
        path = normalize_path(_text(args, "file_path", MAX_PATH_CHARS))
        if not access.file_is_indexed(self._owner_id, self._repo_id, path):
            return {"error": "file_not_in_index"}
        reverse: dict[str, list[str]] = {}
        for to_path, from_path in access.reverse_links(self._owner_id, self._repo_id):
            reverse.setdefault(to_path, []).append(from_path)
        dependents = bfs_dependents(reverse, path)[:DEPENDENT_LIMIT]
        if not dependents:
            return {"result": "No indexed files import this file."}
        lines = [f"{p} (depth {d})" for p, d in dependents]
        return {"result": "\n".join(lines)}


def _text(args: dict[str, Any], key: str, max_chars: int) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > max_chars:
        raise _BadArguments
    return value.strip()
