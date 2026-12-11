"""Line-window chunker (T067). Used for md, json, yaml, and for oversized structural units.

Pieces are at most CHUNK_MAX_CHARS characters, cut on line boundaries. Each piece after the first
starts with the last CHUNK_OVERLAP_CHARS characters of the previous piece.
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
