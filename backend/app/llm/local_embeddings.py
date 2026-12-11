"""Local embeddings with fastembed (ONNX, CPU). No API quota and no data leaves the machine.

Model: BAAI/bge-large-en-v1.5, 1024 dimensions, normalized vectors. The first run downloads the model
(about 1.3 GB) into the fastembed cache. Vectors must come from the same model for documents and
queries, so switching providers requires re-indexing every repository.
"""

from fastembed import TextEmbedding

LOCAL_EMBEDDING_MODEL = "BAAI/bge-large-en-v1.5"
LOCAL_EMBEDDING_DIM = 1024
# Texts per model pass. The pipeline sends 64 at a time; running them all in one pass used about 8 GB
# of RAM on a 15 GB machine and was killed by the OOM killer.
LOCAL_BATCH_SIZE = 8


class LocalEmbeddings:
    def __init__(self, model: str = LOCAL_EMBEDDING_MODEL) -> None:
        self._model = TextEmbedding(model_name=model)

    def embed_documents(self, texts: list[str]) -> tuple[list[list[float]], int]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), LOCAL_BATCH_SIZE):
            batch = texts[start : start + LOCAL_BATCH_SIZE]
            vectors.extend(
                v.tolist() for v in self._model.passage_embed(batch, batch_size=LOCAL_BATCH_SIZE)
            )
        # Local models don't report tokens. Use the same 4-characters-per-token estimate as Gemini.
        tokens = sum(len(t) for t in texts) // 4
        return vectors, tokens

    def embed_query(self, text: str) -> list[float]:
        # query_embed adds the model's retrieval instruction prefix for queries.
        return next(iter(self._model.query_embed([text]))).tolist()
