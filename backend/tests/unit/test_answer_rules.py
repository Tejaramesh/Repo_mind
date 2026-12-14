"""Answer rules (T053, FR-023, FR-024, research R15)."""

import pytest

from app.agent.loop import AnswerUnavailable
from app.retrieval.answer import FALLBACK, answer_question
from app.retrieval.search import Chunk
from tests.fakes.generation import FakeGenerationClient


def _chunks(scores: list[float]) -> list[Chunk]:
    return [Chunk(i, f"app/file{i}.py", 1, 5, f"def f{i}(): pass", s) for i, s in enumerate(scores)]


def _reply(indices: list[int], text: str = "It is in the file.") -> str:
    import json

    return json.dumps({"answer": text, "citations": [{"chunk_index": i} for i in indices]})


def test_top_score_below_minimum_returns_fallback_without_model_call() -> None:
    gen = FakeGenerationClient()
    result = answer_question("q", _chunks([0.1, 0.05]), gen, min_score=0.3, high_score=0.6)
    assert result.answer == FALLBACK
    assert result.confidence is None
    assert gen.call_count == 0


def test_score_between_min_and_high_is_low_confidence() -> None:
    gen = FakeGenerationClient([_reply([0])])
    result = answer_question("q", _chunks([0.45]), gen, min_score=0.3, high_score=0.6)
    assert result.confidence == "low"
    assert result.citations[0].file_path == "app/file0.py"


def test_score_at_or_above_high_is_high_confidence() -> None:
    gen = FakeGenerationClient([_reply([0])])
    result = answer_question("q", _chunks([0.6]), gen, min_score=0.3, high_score=0.6)
    assert result.confidence == "high"


def test_out_of_range_citations_are_dropped() -> None:
    gen = FakeGenerationClient([_reply([0, 7, 99])])
    result = answer_question("q", _chunks([0.9]), gen, min_score=0.3, high_score=0.6)
    assert [c.file_path for c in result.citations] == ["app/file0.py"]


def test_no_valid_citation_returns_fallback() -> None:
    gen = FakeGenerationClient([_reply([42])])
    result = answer_question("q", _chunks([0.9]), gen, min_score=0.3, high_score=0.6)
    assert result.answer == FALLBACK
    assert result.confidence is None


def test_malformed_json_is_retried_once_then_succeeds() -> None:
    gen = FakeGenerationClient(["not json at all", _reply([0])])
    result = answer_question("q", _chunks([0.9]), gen, min_score=0.3, high_score=0.6)
    assert gen.call_count == 2
    assert result.confidence == "high"


def test_two_malformed_replies_raise_answer_unavailable() -> None:
    gen = FakeGenerationClient(["garbage", "still garbage"])
    with pytest.raises(AnswerUnavailable):
        answer_question("q", _chunks([0.9]), gen, min_score=0.3, high_score=0.6)
