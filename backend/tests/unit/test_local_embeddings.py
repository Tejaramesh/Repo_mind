"""Local embedding wrapper and provider switch. The real model is not loaded here (large download)."""

import numpy as np
import pytest

from app.llm import local_embeddings
from app.llm.local_embeddings import LOCAL_EMBEDDING_DIM, LocalEmbeddings


class _StubModel:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.calls: list[int] = []

    def passage_embed(self, texts, batch_size=None):
        self.calls.append(len(texts))
        for _ in texts:
            yield np.ones(LOCAL_EMBEDDING_DIM, dtype=np.float32)

    def query_embed(self, texts):
        for _ in texts:
            yield np.full(LOCAL_EMBEDDING_DIM, 0.5, dtype=np.float32)


@pytest.fixture
def stub(monkeypatch):
    monkeypatch.setattr(local_embeddings, "TextEmbedding", _StubModel)
    return LocalEmbeddings()


def test_documents_return_one_vector_per_text_at_1024_dims(stub) -> None:
    vectors, tokens = stub.embed_documents(["a = 1", "b = 2"])
    assert len(vectors) == 2
    assert all(len(v) == LOCAL_EMBEDDING_DIM for v in vectors)
    assert tokens == len("a = 1" + "b = 2") // 4


def test_query_returns_one_vector_of_1024_dims(stub) -> None:
    vector = stub.embed_query("how is login handled?")
    assert len(vector) == LOCAL_EMBEDDING_DIM
    assert isinstance(vector[0], float)


def test_provider_setting_selects_local_or_gemini(monkeypatch) -> None:
    from app import providers
    from app.config import get_settings
    from app.llm.gemini_embeddings import GeminiEmbeddings

    monkeypatch.setattr(local_embeddings, "TextEmbedding", _StubModel)
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder-not-a-secret")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    get_settings.cache_clear()
    try:
        assert isinstance(providers._embedding_for(get_settings()), LocalEmbeddings)
        monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
        get_settings.cache_clear()
        assert isinstance(providers._embedding_for(get_settings()), GeminiEmbeddings)
        monkeypatch.setenv("EMBEDDING_PROVIDER", "unknown-provider")
        get_settings.cache_clear()
        with pytest.raises(RuntimeError, match="EMBEDDING_PROVIDER"):
            providers._embedding_for(get_settings())
    finally:
        get_settings.cache_clear()


def test_large_requests_are_split_into_small_model_passes(monkeypatch) -> None:
    created: list[_StubModel] = []

    def make(model_name: str) -> _StubModel:
        model = _StubModel(model_name)
        created.append(model)
        return model

    monkeypatch.setattr(local_embeddings, "TextEmbedding", make)
    embedder = LocalEmbeddings()
    vectors, _ = embedder.embed_documents([f"t{i}" for i in range(64)])
    assert len(vectors) == 64
    assert max(created[0].calls) <= local_embeddings.LOCAL_BATCH_SIZE
    assert sum(created[0].calls) == 64
