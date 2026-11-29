from functools import lru_cache
from typing import Protocol


class Embedder(Protocol):
    dim: int

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class E5Embedder:
    """Wraps a multilingual-e5 model.

    E5 models are trained with prefixes: stored text must start with "passage: "
    and the search question with "query: ". Skipping them still runs but gives
    noticeably worse retrieval. Vectors are L2-normalised, so cosine similarity
    is just the dot product.
    """

    def __init__(self, model_name: str):
        # Imported here because it pulls in torch, which is slow to import.
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)
        self.dim: int = self._model.get_embedding_dimension()

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._encode([f"passage: {text}" for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([f"query: {text}"])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode(texts, batch_size=32, normalize_embeddings=True)
        return vectors.tolist()


@lru_cache
def get_embedder() -> E5Embedder:
    """Load the configured model once and reuse it (loading takes seconds)."""
    from app.config import settings

    embedder = E5Embedder(settings.embedding_model)
    if embedder.dim != settings.embedding_dim:
        raise RuntimeError(
            f"{settings.embedding_model} produces {embedder.dim}-dim vectors but "
            f"EMBEDDING_DIM is {settings.embedding_dim}. Fix EMBEDDING_DIM in .env "
            "(and recreate the chunks table if it already exists)."
        )
    return embedder