"""PAT shape and storage rules (T035, FR-043, SC-024)."""

from app.auth import api_tokens


def test_token_has_prefix_and_is_long() -> None:
    token = api_tokens.generate_token()
    assert token.startswith("rmpat_")
    assert len(token) > 40


def test_hash_is_sha256_hex_and_not_the_value() -> None:
    token = api_tokens.generate_token()
    digest = api_tokens.hash_token(token)
    assert len(digest) == 64
    assert token not in digest
