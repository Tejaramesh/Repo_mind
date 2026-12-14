"""Python chunker (T068): top-level units from ast; module code between units forms its own unit.

Units longer than the cap are split with text windows. A parse failure falls back to text windows for
the whole file.
"""

import ast

from app.ingestion.chunking.text_windows import Piece, pack_units, span_units, split_unit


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

    units: list[Piece] = []
    cursor = 1
    total = len(lines)
    for node in tree.body:
        start, end = _unit_span(node)
        if start > cursor:
            units.extend(span_units(lines, cursor, start - 1))  # module-level code between units
        units.extend(span_units(lines, start, end))
        cursor = end + 1
    if cursor <= total:
        units.extend(span_units(lines, cursor, total))
    return pack_units(units)
