from functools import lru_cache
from typing import Protocol

import numpy as np

from app.model_files import MODEL_NAME, download_model

BATCH_SIZE = 16


class Embedder(Protocol):
    dim: int

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class E5Embedder:
    """Runs multilingual-e5-small with ONNX Runtime (no torch).

    E5 models are trained with prefixes: stored text must start with "passage: "
    and the search question with "query: ". Skipping them still runs but gives
    noticeably worse retrieval. A text's vector is the mean of its token vectors,
    L2-normalised, so cosine similarity is just the dot product.
    """

    def __init__(self, model_name: str):
        if model_name != MODEL_NAME:
            raise ValueError(f"Only {MODEL_NAME} is supported, not {model_name}.")
        self._session, self._tokenizer = load_model()
        self.dim: int = self._session.get_outputs()[0].shape[-1]
        self._inputs = {item.name for item in self._session.get_inputs()}

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._encode([f"passage: {text}" for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([f"query: {text}"])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            encoded = self._tokenizer.encode_batch(texts[start : start + BATCH_SIZE])
            mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
            feed = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            feed = {name: value for name, value in feed.items() if name in self._inputs}
            tokens = self._session.run(None, feed)[0]  # (batch, tokens, dim)
            weights = mask[:, :, None].astype(np.float32)
            mean = (tokens * weights).sum(axis=1) / weights.sum(axis=1)
            mean /= np.linalg.norm(mean, axis=1, keepdims=True)
            vectors.extend(mean.tolist())
        return vectors


def load_model():
    """The ONNX session and tokenizer. Downloads the files first if they are missing."""
    # Imported here so that requests which embed nothing do not pay for them
    import onnxruntime
    from tokenizers import Tokenizer

    folder = download_model()
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    session = onnxruntime.InferenceSession(
        str(folder / "model.onnx"), providers=["CPUExecutionProvider"]
    )
    return session, tokenizer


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