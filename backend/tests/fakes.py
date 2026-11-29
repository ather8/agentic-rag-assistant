import hashlib
import math
import re

DIM = 384


class FakeEmbedder:
    """Deterministic, offline stand-in for the real model.

    Each word is hashed to one of `dim` buckets (feature hashing), so texts that
    share words get similar vectors. That is enough to test retrieval for real:
    a question about "capital of France" lands near a passage that says it.
    """

    def __init__(self, dim: int = DIM):
        self.dim = dim

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for word in re.findall(r"\w+", text.lower()):
            # md5, not hash(): Python's hash() changes between runs
            bucket = int(hashlib.md5(word.encode("utf-8")).hexdigest(), 16) % self.dim
            vec[bucket] += 1.0
        norm = math.sqrt(sum(x * x for x in vec))
        if norm == 0:
            # A zero vector has undefined cosine distance (NaN in pgvector)
            vec[0] = 1.0
            return vec
        return [x / norm for x in vec]