"""Hybrid retrieval: question terms and rank fusion (pure functions, no database)."""

from app.retrieval.search import merge, search_terms


def test_search_terms_drop_stopwords_and_keep_file_names() -> None:
    assert search_terms("what is technology used in this project?") == ["technology"]
    assert search_terms("How do I use chalk to color text in package.json?") == [
        "chalk",
        "color",
        "text",
        "package.json",
    ]


def test_search_terms_are_distinct_and_bounded() -> None:
    terms = search_terms(" ".join(f"word{i}" for i in range(20)) + " word1")
    assert len(terms) == 8
    assert len(terms) == len(set(terms))


def _row(path: str, score: float = 0.0) -> dict:
    return {"file_path": path, "start_line": 1, "end_line": 2, "content": path, "score": score}


def test_rank_fusion_prefers_passages_found_by_both_searches() -> None:
    vector = [_row("a", 0.4), _row("b", 0.3)]
    keyword = [{**_row("c"), "hits": 2}, {**_row("b"), "hits": 1}]
    merged = merge(vector, keyword, 3)
    assert [row["file_path"] for row, _ in merged] == ["b", "a", "c"]


def test_keyword_only_hits_keep_a_zero_vector_score() -> None:
    merged = merge([_row("a", 0.4)], [{**_row("c"), "hits": 1}], 2)
    scores = {row["file_path"]: score for row, score in merged}
    assert scores == {"a": 0.4, "c": 0.0}


def test_merge_respects_the_limit() -> None:
    merged = merge([_row(f"v{i}", 0.5) for i in range(5)], [], 3)
    assert len(merged) == 3
