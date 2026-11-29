import sys
import types

import numpy as np
import pytest

from app.embeddings import E5Embedder


class FakeSentenceTransformer:
    """Stands in for the real model so tests run instantly and offline."""

    instances: list["FakeSentenceTransformer"] = []

    def __init__(self, model_name: str):
        self.model_name = model_name
        self.encode_calls: list[dict] = []
        FakeSentenceTransformer.instances.append(self)

    def get_embedding_dimension(self) -> int:
        return 4

    def encode(self, texts, batch_size, normalize_embeddings):
        self.encode_calls.append({"texts": texts, "normalize": normalize_embeddings})
        return np.full((len(texts), 4), 0.5)


@pytest.fixture
def fake_model(monkeypatch):
    FakeSentenceTransformer.instances.clear()
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return FakeSentenceTransformer


def test_loads_the_requested_model_and_reports_its_dimension(fake_model):
    embedder = E5Embedder("intfloat/multilingual-e5-small")
    assert fake_model.instances[0].model_name == "intfloat/multilingual-e5-small"
    assert embedder.dim == 4


def test_passages_get_the_passage_prefix(fake_model):
    embedder = E5Embedder("any-model")
    vectors = embedder.embed_passages(["Paris is in France.", "باريس في فرنسا."])
    call = fake_model.instances[0].encode_calls[0]
    assert call["texts"] == ["passage: Paris is in France.", "passage: باريس في فرنسا."]
    assert len(vectors) == 2


def test_queries_get_the_query_prefix(fake_model):
    embedder = E5Embedder("any-model")
    vector = embedder.embed_query("What is the capital?")
    call = fake_model.instances[0].encode_calls[0]
    assert call["texts"] == ["query: What is the capital?"]
    assert vector == [0.5, 0.5, 0.5, 0.5]


def test_vectors_are_requested_normalised(fake_model):
    embedder = E5Embedder("any-model")
    embedder.embed_query("hello")
    assert fake_model.instances[0].encode_calls[0]["normalize"] is True


def test_no_passages_means_no_model_call(fake_model):
    embedder = E5Embedder("any-model")
    assert embedder.embed_passages([]) == []
    assert fake_model.instances[0].encode_calls == []