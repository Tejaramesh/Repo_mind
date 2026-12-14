"""Tool loop and read-only repository tools (constitution V). The database access layer is replaced."""

import json
import uuid

import pytest

from app.agent import tools as tools_module
from app.agent.loop import (
    MAX_CALLS_PER_ROUND,
    MAX_TOOL_ROUNDS,
    AnswerUnavailable,
    MalformedReply,
    run_tool_loop,
)
from app.agent.tools import RepoTools
from app.llm.generation import ModelTurn, ToolCall
from app.retrieval.answer import FALLBACK, answer_question
from app.retrieval.search import Chunk
from tests.fakes.generation import FakeGenerationClient

OWNER = "1001"
REPO = uuid.UUID("00000000-0000-0000-0000-0000000000aa")


def _chunk(index: int, path: str, score: float = 0.9) -> Chunk:
    return Chunk(index, path, 1, 4, f"def f{index}(): pass", score)


def _reply(indices: list[int], text: str = "Answer.") -> str:
    return json.dumps({"answer": text, "citations": [{"chunk_index": i} for i in indices]})


def _call(name: str, **args) -> ModelTurn:
    return ModelTurn(
        text=None,
        tool_calls=(ToolCall(name=name, args=args),),
        raw=("raw-turn", name),
    )


class FakeAccess:
    """Stands in for app.db.access. Records the owner and repo every call receives."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, uuid.UUID]] = []
        self.indexed = {"pkg/core.py", "app.py"}
        self.search_rows = [
            {
                "file_path": "pkg/core.py",
                "start_line": 1,
                "end_line": 4,
                "content": "x",
                "score": 0.8,
            }
        ]
        self.links = [("pkg/core.py", "app.py")]

    def search_chunks(self, owner_id, repo_id, vector, k=8, conn=None):
        self.seen.append((owner_id, repo_id))
        return list(self.search_rows)

    def file_is_indexed(self, owner_id, repo_id, file_path, conn=None):
        self.seen.append((owner_id, repo_id))
        return file_path in self.indexed

    def file_chunk_rows(self, owner_id, repo_id, file_path, limit=6, conn=None):
        self.seen.append((owner_id, repo_id))
        return [
            {"file_path": file_path, "start_line": 1, "end_line": 4, "content": "y", "score": 0.0}
        ]

    def indexed_paths(self, owner_id, repo_id, limit=300, conn=None):
        self.seen.append((owner_id, repo_id))
        return ["README.md", "package.json", "pkg/core.py", "app.py"][:limit]

    def reverse_links(self, owner_id, repo_id, conn=None):
        self.seen.append((owner_id, repo_id))
        return list(self.links)


class FakeEmbedding:
    def embed_query(self, text: str) -> list[float]:
        return [0.0]


@pytest.fixture
def access(monkeypatch) -> FakeAccess:
    fake = FakeAccess()
    monkeypatch.setattr(tools_module, "access", fake)
    return fake


def _tools(chunks=None) -> RepoTools:
    return RepoTools(OWNER, REPO, FakeEmbedding(), chunks or [])


def test_tool_result_is_sent_back_and_its_chunk_can_be_cited(access) -> None:
    gen = FakeGenerationClient([_call("search_code", query="core"), _reply([1])])
    tools = _tools([_chunk(0, "notes.md", 0.9)])
    result = answer_question("q", [_chunk(0, "notes.md")], gen, 0.3, 0.6, tools=tools)

    assert gen.offered[0] == ["search_code", "read_file", "get_repo_overview", "list_dependents"]
    tool_reply = gen.transcripts[1][-1][0]
    assert tool_reply.name == "search_code"
    assert "<<<DATA>>>" in tool_reply.payload["result"]
    assert [c.file_path for c in result.citations] == ["pkg/core.py"]
    assert result.citations[0].start_line == 1


def test_citing_an_index_never_returned_is_dropped(access) -> None:
    gen = FakeGenerationClient([_reply([5])])
    tools = _tools([_chunk(0, "notes.md")])
    result = answer_question("q", [_chunk(0, "notes.md")], gen, 0.3, 0.6, tools=tools)
    assert result.answer == FALLBACK


def test_round_cap_withholds_tools_and_the_model_must_reply(access) -> None:
    script = [_call("search_code", query=f"q{i}") for i in range(MAX_TOOL_ROUNDS)]
    gen = FakeGenerationClient([*script, _reply([0])])
    answer_question("q", [_chunk(0, "notes.md")], gen, 0.3, 0.6, tools=_tools([_chunk(0, "n.md")]))
    assert gen.offered[-1] == []
    assert gen.call_count == MAX_TOOL_ROUNDS + 1


def test_calls_beyond_the_per_round_limit_get_an_error_reply(access) -> None:
    calls = tuple(ToolCall(name="search_code", args={"query": f"q{i}"}) for i in range(6))
    gen = FakeGenerationClient([ModelTurn(text=None, tool_calls=calls, raw="raw"), _reply([0])])
    answer_question("q", [_chunk(0, "n.md")], gen, 0.3, 0.6, tools=_tools([_chunk(0, "n.md")]))
    replies = gen.transcripts[1][-1]
    assert len(replies) == 6
    assert [r.payload.get("error") for r in replies[MAX_CALLS_PER_ROUND:]] == [
        "call_limit_reached"
    ] * 2


def test_tool_request_without_offered_tools_counts_as_malformed() -> None:
    gen = FakeGenerationClient([_call("search_code", query="x"), _call("search_code", query="y")])

    def finish(text: str) -> str:
        if not text:
            raise MalformedReply
        return text

    with pytest.raises(AnswerUnavailable):
        run_tool_loop(gen, "sys", "q", finish)
    assert gen.call_count == 2


def test_unknown_tool_and_bad_arguments_return_error_payloads(access) -> None:
    tools = _tools()
    assert tools.call(ToolCall("write_file", {})) == {"error": "unknown_tool"}
    assert tools.call(ToolCall("search_code", {"query": 5})) == {"error": "invalid_arguments"}
    assert tools.call(ToolCall("read_file", {"file_path": "x" * 400})) == {
        "error": "invalid_arguments"
    }


def test_read_file_refuses_paths_outside_the_index(access) -> None:
    result = _tools().call(ToolCall("read_file", {"file_path": "../../etc/passwd"}))
    assert result == {"error": "file_not_in_index"}


def test_list_dependents_reports_depth_for_indexed_file(access) -> None:
    result = _tools().call(ToolCall("list_dependents", {"file_path": "pkg/core.py"}))
    assert result == {"result": "app.py (depth 1)"}


def test_model_supplied_identifiers_are_ignored(access) -> None:
    tools = _tools()
    tools.call(ToolCall("search_code", {"query": "x", "owner_id": "9999", "repo_id": "other"}))
    assert access.seen[-1] == (OWNER, REPO)


def test_evidence_numbers_are_stable_and_deduplicated(access) -> None:
    tools = _tools([_chunk(0, "a.py")])
    first = tools.evidence.add(
        [{"file_path": "a.py", "start_line": 1, "end_line": 4, "content": "x", "score": 0.1}]
    )
    second = tools.evidence.add(
        [{"file_path": "b.py", "start_line": 1, "end_line": 4, "content": "y", "score": 0.1}]
    )
    assert first[0].index == 0
    assert second[0].index == 1
    assert tools.evidence.get(1).file_path == "b.py"


def test_malformed_reply_is_followed_by_a_correction_not_a_replay(access) -> None:
    from app.retrieval.answer import JSON_CORRECTION

    gen = FakeGenerationClient(["not json", _reply([0])])
    answer_question("q", [_chunk(0, "n.md")], gen, 0.3, 0.6, tools=_tools([_chunk(0, "n.md")]))
    second_transcript = gen.transcripts[1]
    assert second_transcript[-1] == JSON_CORRECTION
    assert isinstance(second_transcript[-2], ModelTurn)
    assert second_transcript[-2].text == "not json"


def test_overload_is_retried_then_succeeds(monkeypatch) -> None:
    from google.genai import errors

    from app.llm import gemma

    sleeps: list[float] = []
    monkeypatch.setattr(gemma.time, "sleep", sleeps.append)
    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] <= len(gemma.RETRY_DELAYS_S):
            raise errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE"}}, None)
        return "ok"

    assert gemma.GemmaGeneration._with_retry(flaky) == "ok"
    assert sleeps == list(gemma.RETRY_DELAYS_S)


def test_persistent_overload_raises_answer_unavailable(monkeypatch) -> None:
    from google.genai import errors

    from app.agent.loop import AnswerUnavailable
    from app.llm import gemma

    monkeypatch.setattr(gemma.time, "sleep", lambda _s: None)

    def always_busy():
        raise errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE"}}, None)

    with pytest.raises(AnswerUnavailable):
        gemma.GemmaGeneration._with_retry(always_busy)


def test_overview_lists_files_and_reads_root_readme_and_manifest(access) -> None:
    result = _tools().call(ToolCall("get_repo_overview", {"max_files": 3}))
    body = result["result"]
    assert "<<<DATA>>>" in body and "<<<END DATA>>>" in body
    assert "README.md" in body and "package.json" in body
    assert "pkg/core.py" in body  # listed, not read
    assert "[chunk" in body  # README and manifest passages are read


def test_overview_clamps_the_file_limit(access) -> None:
    result = _tools().call(ToolCall("get_repo_overview", {"max_files": 10**6}))
    assert "Indexed files: 4" in result["result"]
