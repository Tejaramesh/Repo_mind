"""Streaming answer format (spec 004): inline [n] citations are checked against the passages seen."""

from app.agent.tools import Evidence
from app.retrieval.search import Chunk
from app.retrieval.stream_answer import finish


def _chunk(index: int) -> Chunk:
    return Chunk(
        index=index, file_path=f"f{index}.py", start_line=1, end_line=5, content="x", score=0.9
    )


def test_valid_citation_is_kept_and_recorded() -> None:
    text, cited = finish("It returns x [3].", Evidence([_chunk(3)]))
    assert text == "It returns x [3]."
    assert [c.file_path for c in cited] == ["f3.py"]


def test_unknown_citation_is_removed_from_text() -> None:
    text, cited = finish("It returns x [9].", Evidence([_chunk(3)]))
    assert "[9]" not in text
    assert cited == []


def test_repeated_citation_is_listed_once_in_order_of_first_use() -> None:
    evidence = Evidence([_chunk(1), _chunk(2)])
    _, cited = finish("A [2]. B [1]. C [2].", evidence)
    assert [c.file_path for c in cited] == ["f2.py", "f1.py"]


def test_passage_read_through_a_tool_can_be_cited() -> None:
    evidence = Evidence([_chunk(0)])
    evidence.add(
        [{"file_path": "g.py", "start_line": 1, "end_line": 2, "content": "y", "score": 0.0}]
    )
    _, cited = finish("From the tool [1].", evidence)
    assert [c.file_path for c in cited] == ["g.py"]


def test_cited_chunks_announces_each_valid_passage_once() -> None:
    from app.retrieval.stream_answer import cited_chunks

    evidence = Evidence([_chunk(1), _chunk(2)])
    announced: set[int] = set()
    assert [
        c.index for c in cited_chunks("Text [1", evidence, announced)
    ] == []  # marker not complete yet
    assert [c.index for c in cited_chunks("Text [1]. More [1] [2]", evidence, announced)] == [1, 2]
    assert cited_chunks("Text [1]. More [2]", evidence, announced) == []


def test_cited_chunks_ignores_unknown_passages() -> None:
    from app.retrieval.stream_answer import cited_chunks

    assert cited_chunks("Says [9].", Evidence([_chunk(1)]), set()) == []
