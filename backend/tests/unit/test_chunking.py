"""Chunking rules (T057, FR-008 of the plan, constitution: ast for Python, tree-sitter for JS and TS)."""

from app.config import CHUNK_MAX_CHARS, CHUNK_OVERLAP_CHARS
from app.ingestion.chunking import chunk_file


def test_python_top_level_units_are_chunked_separately() -> None:
    src = "import os\n\n\ndef one():\n    return 1\n\n\nclass Two:\n    pass\n"
    pieces = chunk_file("app/mod.py", src)
    contents = [p.content for p in pieces]
    assert any("def one" in c for c in contents)
    assert any("class Two" in c for c in contents)
    assert any("import os" in c for c in contents)


def test_javascript_top_level_units() -> None:
    src = "import x from 'y';\n\nexport function f(a) {\n  return a;\n}\n\nclass C {}\n"
    pieces = chunk_file("web/app.js", src)
    joined = "\n".join(p.content for p in pieces)
    assert "export function f" in joined
    assert "class C" in joined


def test_typescript_top_level_units() -> None:
    src = "export const a: number = 1;\n\ninterface I {\n  x: string;\n}\n"
    pieces = chunk_file("web/app.ts", src)
    joined = "\n".join(p.content for p in pieces)
    assert "export const a" in joined
    assert "interface I" in joined


def test_oversized_unit_is_split_with_overlap() -> None:
    body = "\n".join(f"    value_{i} = {'x' * 60}" for i in range(80))
    src = f"def big():\n{body}\n"
    pieces = chunk_file("app/big.py", src)
    assert len(pieces) > 1
    for piece in pieces:
        assert len(piece.content) <= CHUNK_MAX_CHARS + CHUNK_OVERLAP_CHARS
    # Each piece after the first starts with the tail of the previous piece.
    first_tail = pieces[0].content[-CHUNK_OVERLAP_CHARS:]
    assert pieces[1].content.startswith(first_tail[:20])


def test_python_parse_failure_falls_back_to_line_windows() -> None:
    src = "def broken(:\n    pass\n"
    pieces = chunk_file("app/broken.py", src)
    assert pieces
    assert pieces[0].start_line == 1


def test_markdown_is_chunked_as_text() -> None:
    src = "# Title\n\nSome prose.\n"
    pieces = chunk_file("docs/readme.md", src)
    assert len(pieces) == 1
    assert pieces[0].start_line == 1 and pieces[0].end_line == 3


def test_long_single_line_pieces_have_valid_line_ranges() -> None:
    """A minified line longer than the cap is split into segments on one line. Every piece must have
    end_line >= start_line, or the database check constraint rejects the whole index job."""
    from app.config import CHUNK_MAX_CHARS

    src = "x" * (CHUNK_MAX_CHARS * 3) + "\n" + "y = 1\n" + "z" * (CHUNK_MAX_CHARS * 2) + "\n"
    pieces = chunk_file("vendor/app.min.js", src)
    assert pieces
    assert all(p.end_line >= p.start_line >= 1 for p in pieces)
    assert all(p.content.strip() for p in pieces)


def _constants(count: int) -> str:
    return "".join(f"value_{i} = {i}\n" for i in range(count))


def test_small_python_units_are_packed_into_few_pieces() -> None:
    pieces = chunk_file("app/consts.py", _constants(400))
    assert 1 < len(pieces) < 10
    assert all(len(p.content) <= CHUNK_MAX_CHARS for p in pieces)


def test_packed_piece_content_matches_its_line_range() -> None:
    src = _constants(400)
    lines = src.splitlines(keepends=True)
    for piece in chunk_file("app/consts.py", src):
        assert piece.content == "".join(lines[piece.start_line - 1 : piece.end_line])


def test_packed_pieces_overlap_by_whole_units_within_budget() -> None:
    src = _constants(400)
    lines = src.splitlines(keepends=True)
    pieces = chunk_file("app/consts.py", src)
    for prev, nxt in zip(pieces, pieces[1:], strict=False):
        assert nxt.start_line > prev.start_line
        assert nxt.start_line <= prev.end_line  # at least one repeated unit
        repeated = "".join(lines[nxt.start_line - 1 : prev.end_line])
        assert len(repeated) <= CHUNK_OVERLAP_CHARS


def test_blank_lines_between_units_never_form_a_piece() -> None:
    src = "def a():\n    return 1\n" + "\n" * 50 + "def b():\n    return 2\n"
    pieces = chunk_file("app/gaps.py", src)
    assert pieces
    assert all(p.content.strip() for p in pieces)


def test_typescript_small_nodes_are_packed_into_few_pieces() -> None:
    src = "".join(f"export const v{i} = {i};\n" for i in range(300))
    pieces = chunk_file("web/consts.ts", src)
    assert 1 < len(pieces) < 20
    assert all(len(p.content) <= CHUNK_MAX_CHARS for p in pieces)
