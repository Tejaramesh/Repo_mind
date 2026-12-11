"""Chunk dispatch by file extension (constitution: ast for Python, tree-sitter for JS and TS)."""

from pathlib import PurePosixPath

from app.ingestion.chunking.js_ts_tree_sitter import chunk_js_ts
from app.ingestion.chunking.python_ast import chunk_python
from app.ingestion.chunking.text_windows import Piece, split_unit


def chunk_file(path: str, text: str) -> list[Piece]:
    suffix = PurePosixPath(path).suffix.lower()
    if suffix == ".py":
        return chunk_python(text)
    if suffix in (".js", ".ts"):
        return chunk_js_ts(text, is_typescript=(suffix == ".ts"))
    return split_unit(text.splitlines(keepends=True), 1)


__all__ = ["Piece", "chunk_file"]
