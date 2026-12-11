"""SC-028: the configured generation model equals the ID pinned in README.md (T047)."""

from pathlib import Path

from app.config import EMBEDDING_DIM, EMBEDDING_MODEL, GENERATION_MODEL

README = Path(__file__).resolve().parents[3] / "README.md"


def test_generation_model_matches_readme() -> None:
    text = README.read_text(encoding="utf-8")
    assert f"`{GENERATION_MODEL}`" in text


def test_embedding_model_and_dimension_match_readme() -> None:
    text = README.read_text(encoding="utf-8")
    assert f"`{EMBEDDING_MODEL}`" in text
    assert EMBEDDING_DIM == 1024
