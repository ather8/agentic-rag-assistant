"""The embedding model files: a pinned copy of multilingual-e5-small, exported to ONNX."""

import hashlib
from pathlib import Path

import httpx

MODEL_NAME = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "e5-small"

# local name -> (path in the model repository, expected SHA-256 or None)
FILES = {
    "model.onnx": (
        "onnx/model_qint8_avx512_vnni.onnx",
        "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    ),
    "tokenizer.json": ("tokenizer.json", None),
}


def download_model(target: Path = MODEL_DIR) -> Path:
    """Fetch any missing file. A file appears only once it is complete and checked."""
    target.mkdir(parents=True, exist_ok=True)
    for name, (remote, sha256) in FILES.items():
        path = target / name
        if path.exists():
            continue
        url = f"https://huggingface.co/{MODEL_NAME}/resolve/{REVISION}/{remote}"
        partial = target / f"{name}.part"
        digest = hashlib.sha256()
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with partial.open("wb") as file:
                for block in response.iter_bytes():
                    digest.update(block)
                    file.write(block)
        if sha256 and digest.hexdigest() != sha256:
            partial.unlink()
            raise RuntimeError(f"Checksum mismatch for {remote}.")
        partial.replace(path)
    return target
