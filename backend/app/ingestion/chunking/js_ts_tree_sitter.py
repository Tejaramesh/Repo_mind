"""JavaScript and TypeScript chunker (T069) using tree-sitter top-level nodes as units."""

import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
from tree_sitter import Language, Parser

from app.ingestion.chunking.text_windows import Piece, pack_units, span_units, split_unit

_JS = Parser(Language(tsjs.language()))
_TS = Parser(Language(tsts.language_typescript()))


def chunk_js_ts(text: str, is_typescript: bool) -> list[Piece]:
    lines = text.splitlines(keepends=True)
    parser = _TS if is_typescript else _JS
    tree = parser.parse(text.encode("utf-8"))
    if tree.root_node.has_error:
        return split_unit(lines, 1)

    units: list[Piece] = []
    cursor = 1  # first line not yet emitted
    for node in tree.root_node.named_children:
        start = node.start_point[0] + 1
        end = node.end_point[0] + 1
        if start > cursor:
            units.extend(span_units(lines, cursor, start - 1))  # code between top-level nodes
        units.extend(span_units(lines, start, end))
        cursor = end + 1
    if cursor <= len(lines):
        units.extend(span_units(lines, cursor, len(lines)))
    return pack_units(units)
