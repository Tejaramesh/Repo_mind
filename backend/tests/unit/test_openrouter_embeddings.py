"""OpenRouter embedding client: request shape, batching, ordering, dimension check, retries, key secrecy."""

import json

import httpx
import pytest

from app.config import EMBEDDING_DIM, OPENROUTER_EMBEDDING_MODEL, Settings
from app.llm.openrouter_embeddings import BATCH_SIZE, EmbeddingFailed, OpenRouterEmbeddings
from app.providers import _embedding_for

KEY = "sk-or-test-key-value"


def _vec(seed: int) -> list[float]:
    return [float(seed)] * EMBEDDING_DIM


def _client(handler, sleeps: list[float] | None = None) -> OpenRouterEmbeddings:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenRouterEmbeddings(
        KEY, http=http, sleep=(sleeps.append if sleeps is not None else lambda s: None)
    )


def _ok(request: httpx.Request) -> httpx.Response:
    texts = json.loads(request.content)["input"]
    # Return the items shuffled to prove the client sorts by index.
    data = [{"index": i, "embedding": _vec(len(t))} for i, t in enumerate(texts)]
    data.reverse()
    return httpx.Response(200, json={"data": data, "usage": {"total_tokens": 7 * len(texts)}})


def test_request_shape_and_authorization() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    client = _client(handler)
    vectors, tokens = client.embed_documents(["alpha", "be"])
    assert seen[0].url == "https://openrouter.ai/api/v1/embeddings"
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(seen[0].content)
    assert body == {
        "model": OPENROUTER_EMBEDDING_MODEL,
        "input": ["alpha", "be"],
        "dimensions": EMBEDDING_DIM,
    }
    assert len(vectors) == 2 and len(vectors[0]) == EMBEDDING_DIM
    assert tokens == 14


def test_batches_and_keeps_input_order() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    texts = [("x" * (i + 1)) for i in range(BATCH_SIZE * 2 + 5)]
    vectors, _ = _client(handler).embed_documents(texts)
    assert len(seen) == 3
    assert all(len(v) == EMBEDDING_DIM for v in vectors)
    assert [v[0] for v in vectors] == [float(len(t)) for t in texts]


def test_wrong_dimension_fails_the_job_without_leaking_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.1] * 768}]})

    with pytest.raises(EmbeddingFailed) as excinfo:
        _client(handler).embed_documents(["hello"])
    assert "768" in str(excinfo.value)
    assert KEY not in str(excinfo.value)


def test_rate_limit_is_retried_then_succeeds() -> None:
    attempts = {"n": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, json={"error": "slow down"})
        return _ok(request)

    vectors, _ = _client(handler, sleeps).embed_documents(["hi"])
    assert len(vectors) == 1
    assert attempts["n"] == 2
    assert len(sleeps) == 1


def test_auth_failure_is_not_retried_and_does_not_echo_the_key() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(401, json={"error": f"bad key {KEY}"})

    with pytest.raises(EmbeddingFailed) as excinfo:
        _client(handler).embed_query("hi")
    assert calls["n"] == 1
    assert "HTTP 401" in str(excinfo.value)
    assert KEY not in str(excinfo.value)


def test_provider_wiring_requires_the_openrouter_key() -> None:
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        _embedding_for(Settings(EMBEDDING_PROVIDER="openrouter", OPENROUTER_API_KEY=""))
    client = _embedding_for(Settings(EMBEDDING_PROVIDER="openrouter", OPENROUTER_API_KEY=KEY))
    assert isinstance(client, OpenRouterEmbeddings)


def test_dimensions_are_only_sent_to_models_that_accept_them() -> None:
    client = OpenRouterEmbeddings(KEY, model="baai/bge-m3")
    assert client._body(["x"]) == {"model": "baai/bge-m3", "input": ["x"]}  # noqa: SLF001
