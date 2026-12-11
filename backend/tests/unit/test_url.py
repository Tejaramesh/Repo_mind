"""URL parsing (T059): only https://github.com/{owner}/{name} is accepted."""

import pytest

from app.ingestion.url import InvalidUrl, parse_github_url


def test_accepts_canonical_url_and_lowercases_key() -> None:
    parsed = parse_github_url("https://github.com/Acme/Small-Repo")
    assert parsed.owner == "Acme"
    assert parsed.name == "Small-Repo"
    assert parsed.repo_key == "acme/small-repo"
    assert parsed.source_url == "https://github.com/Acme/Small-Repo"


@pytest.mark.parametrize(
    "url", ["https://github.com/acme/repo.git", "https://github.com/acme/repo/"]
)
def test_strips_trailing_git_and_slash(url: str) -> None:
    assert parse_github_url(url).source_url == "https://github.com/acme/repo"


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/acme/repo",
        "https://gitlab.com/acme/repo",
        "https://github.com/acme",
        "https://github.com/acme/repo/tree/main",
        "https://github.com/acme/..",
        "git@github.com:acme/repo.git",
        "",
    ],
)
def test_rejects_everything_else(url: str) -> None:
    with pytest.raises(InvalidUrl):
        parse_github_url(url)
