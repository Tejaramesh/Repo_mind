"""Python chunker (T068): top-level units from ast; module code between units forms its own unit.

Units longer than the cap are split with text windows. A parse failure falls back to text windows for
the whole file.
"""

import ast

from app.config import CHUNK_MAX_CHARS
from app.ingestion.chunking.text_windows import Piece, split_unit


def _unit_span(node: ast.stmt) -> tuple[int, int]:
    start = node.lineno
    decorators = getattr(node, "decorator_list", [])
    if decorators:
        start = min(start, min(d.lineno for d in decorators))
    return start, node.end_lineno or node.lineno


def chunk_python(text: str) -> list[Piece]:
    lines = text.splitlines(keepends=True)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return split_unit(lines, 1)

    spans: list[tuple[int, int]] = []
    cursor = 1
    total = len(lines)
    for node in tree.body:
        start, end = _unit_span(node)
        if start > cursor:
            spans.append((cursor, start - 1))  # module-level code between units
        spans.append((start, end))
        cursor = end + 1
    if cursor <= total:
        spans.append((cursor, total))

    pieces: list[Piece] = []
    for start, end in spans:
        if end < start:
            continue
        body = lines[start - 1 : end]
        if sum(len(line) for line in body) <= CHUNK_MAX_CHARS:
            pieces.append(Piece(start, end, "".join(body)))
        else:
            pieces.extend(split_unit(body, start))
    return pieces
