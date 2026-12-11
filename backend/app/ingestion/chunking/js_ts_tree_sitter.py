"""JavaScript and TypeScript chunker (T069) using tree-sitter top-level nodes as units."""

import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
from tree_sitter import Language, Parser

from app.config import CHUNK_MAX_CHARS
from app.ingestion.chunking.text_windows import Piece, split_unit

_JS = Parser(Language(tsjs.language()))
_TS = Parser(Language(tsts.language_typescript()))


def chunk_js_ts(text: str, is_typescript: bool) -> list[Piece]:
    lines = text.splitlines(keepends=True)
    parser = _TS if is_typescript else _JS
    tree = parser.parse(text.encode("utf-8"))
    if tree.root_node.has_error:
        return split_unit(lines, 1)

    pieces: list[Piece] = []
    cursor = 1  # first line not yet emitted
    for node in tree.root_node.named_children:
        start = node.start_point[0] + 1
        end = node.end_point[0] + 1
        if start > cursor:
            gap = lines[cursor - 1 : start - 1]
            if "".join(gap).strip():
                pieces.extend(split_unit(gap, cursor))
        body = lines[start - 1 : end]
        if sum(len(line) for line in body) <= CHUNK_MAX_CHARS:
            pieces.append(Piece(start, end, "".join(body)))
        else:
            pieces.extend(split_unit(body, start))
        cursor = end + 1
    if cursor <= len(lines):
        tail = lines[cursor - 1 :]
        if "".join(tail).strip():
            pieces.extend(split_unit(tail, cursor))
    return pieces
