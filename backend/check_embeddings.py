from app.config import settings
from app.embeddings import E5Embedder


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


print(f"Loading {settings.embedding_model} (first run downloads ~0.5 GB)...")
embedder = E5Embedder(settings.embedding_model)
print("vector size:", embedder.dim, "| expected:", settings.embedding_dim)

passages = [
    "Paris is the capital of France.",
    "باريس هي عاصمة فرنسا.",
    "Python is a popular programming language.",
]
questions = ["What is the capital of France?", "ما هي عاصمة فرنسا؟"]

vectors = embedder.embed_passages(passages)
for question in questions:
    query = embedder.embed_query(question)
    print(f"\n{question}")
    ranked = sorted(zip(passages, vectors, strict=True), key=lambda pv: -dot(query, pv[1]))
    for passage, vector in ranked:
        print(f"  {dot(query, vector):.3f}  {passage}")