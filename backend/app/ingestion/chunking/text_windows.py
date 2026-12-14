"""Line-window chunker (T067) and unit packing for structure-aware chunkers.

split_unit cuts text into pieces of at most CHUNK_MAX_CHARS characters on line boundaries. Each
window after the first starts with the last CHUNK_OVERLAP_CHARS characters of the previous window.

pack_units merges small structural units (imports, short functions, constants) into pieces of at most
CHUNK_MAX_CHARS characters. Consecutive packed pieces repeat whole trailing units within
CHUNK_OVERLAP_CHARS, so line ranges stay exact.
"""

from dataclasses import dataclass

from app.config import CHUNK_MAX_CHARS, CHUNK_OVERLAP_CHARS


@dataclass(frozen=True)
class Piece:
    start_line: int  # 1-based, inclusive
    end_line: int  # 1-based, inclusive
    content: str


def split_unit(lines: list[str], first_line: int = 1) -> list[Piece]:
    """Split lines (numbered from first_line) into pieces no longer than CHUNK_MAX_CHARS."""
    pieces: list[Piece] = []
    buf: list[str] = []
    buf_start = first_line
    buf_len = 0
    buf_end = first_line  # last line number actually held in buf
    carry = ""

    def flush(end_line: int) -> None:
        nonlocal buf, carry
        if not buf:
            return
        body = "".join(buf)
        pieces.append(Piece(buf_start, end_line, carry + body))
        carry = body[-CHUNK_OVERLAP_CHARS:] if len(body) > CHUNK_OVERLAP_CHARS else body
        buf = []

    for offset, raw in enumerate(lines):
        line_no = first_line + offset
        # Hard-split a single line longer than the cap.
        segments = [raw[i : i + CHUNK_MAX_CHARS] for i in range(0, len(raw), CHUNK_MAX_CHARS)] or [
            ""
        ]
        for seg in segments:
            seg_len = len(seg) + (1 if not seg.endswith("\n") else 0)
            if buf and buf_len + seg_len + len(carry) > CHUNK_MAX_CHARS:
                flush(buf_end)
                buf_start = line_no
                buf_len = 0
            if not buf:
                buf_start = line_no
            buf.append(seg if seg.endswith("\n") else seg + "\n")
            buf_len += seg_len
            buf_end = line_no
    flush(buf_end)
    return pieces


def span_units(lines: list[str], start: int, end: int) -> list[Piece]:
    """Lines start..end (1-based, inclusive) as one unit when they fit the cap, else as windows."""
    if end < start:
        return []
    body = lines[start - 1 : end]
    if sum(len(line) for line in body) <= CHUNK_MAX_CHARS:
        return [Piece(start, end, "".join(body))]
    return split_unit(body, start)


def pack_units(units: list[Piece]) -> list[Piece]:
    """Merge neighbouring units into pieces of at most CHUNK_MAX_CHARS characters.

    Units must be in source order. Whitespace-only units are dropped. A unit longer than the cap is
    emitted as its own piece. Each packed piece starts with the trailing units of the previous piece
    that fit in CHUNK_OVERLAP_CHARS. A piece always contains at least one unit that is not a repeat.
    """
    pieces: list[Piece] = []
    group: list[Piece] = []  # units of the piece being built, including repeated overlap units
    size = 0
    fresh = 0  # units in group that have not been emitted yet

    def emit() -> None:
        nonlocal group, size, fresh
        if fresh == 0:
            return
        content = "".join(unit.content for unit in group)
        pieces.append(Piece(group[0].start_line, group[-1].end_line, content))
        carry: list[Piece] = []
        budget = 0
        for unit in reversed(group):
            # Never repeat the whole group, or the next piece would contain no new unit.
            if len(carry) + 1 >= len(group) or budget + len(unit.content) > CHUNK_OVERLAP_CHARS:
                break
            carry.insert(0, unit)
            budget += len(unit.content)
        group, size, fresh = carry, budget, 0

    for unit in units:
        if not unit.content.strip():
            continue
        length = len(unit.content)
        if length > CHUNK_MAX_CHARS:
            emit()
            pieces.append(unit)
            group, size, fresh = [], 0, 0
            continue
        if fresh and size + length > CHUNK_MAX_CHARS:
            emit()
        group.append(unit)
        size += length
        fresh += 1
    emit()
    return pieces
