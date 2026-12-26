"""Download the embedding model. Vercel runs this at build time (see vercel.json)."""

from app.model_files import download_model

print(f"Embedding model ready in {download_model()}")
