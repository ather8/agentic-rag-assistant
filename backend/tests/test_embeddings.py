from types import SimpleNamespace

import numpy as np
import pytest

from app import embeddings
from app.embeddings import E5Embedder
from app.model_files import MODEL_NAME


class FakeTokenizer:
    def __init__(self):
        self.texts: list[str] = []

    def encode_batch(self, texts):
        self.texts.extend(texts)
        # The second token is padding, so it must not affect the vector
        return [SimpleNamespace(ids=[5, 1], attention_mask=[1, 0]) for _ in texts]


class FakeSession:
    def get_outputs(self):
        return [SimpleNamespace(shape=["batch", "tokens", 2])]

    def get_inputs(self):
        return [SimpleNamespace(name="input_ids"), SimpleNamespace(name="attention_mask")]

    def run(self, _, feed):
        assert set(feed) == {"input_ids", "attention_mask"}
        row = np.array([[3.0, 4.0], [100.0, 100.0]], dtype=np.float32)
        return [np.stack([row] * len(feed["input_ids"]))]


@pytest.fixture
def tokenizer(monkeypatch):
    fake = FakeTokenizer()
    monkeypatch.setattr(embeddings, "load_model", lambda: (FakeSession(), fake))
    return fake


def test_prefixes_are_added(tokenizer):
    embedder = E5Embedder(MODEL_NAME)
    embedder.embed_passages(["Paris is in France."])
    embedder.embed_query("What is the capital?")
    assert tokenizer.texts == ["passage: Paris is in France.", "query: What is the capital?"]


def test_vector_is_the_normalised_mean_without_padding(tokenizer):
    embedder = E5Embedder(MODEL_NAME)
    assert embedder.dim == 2
    assert embedder.embed_query("hello") == pytest.approx([0.6, 0.8])


def test_many_passages_are_all_returned(tokenizer):
    assert len(E5Embedder(MODEL_NAME).embed_passages(["a"] * 40)) == 40
    assert E5Embedder(MODEL_NAME).embed_passages([]) == []


def test_other_model_names_are_refused():
    with pytest.raises(ValueError):
        E5Embedder("any-model")
