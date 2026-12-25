"""Score the extractive /ask answers on the question set. Uses no language model.

From the backend folder:  python -m evaluation.run_ask_eval
"""

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.embeddings import get_embedder
from app.evaluation import Question, load_questions
from app.generation import ExtractiveGenerator
from app.models import Document
from app.retrieval import RetrievedChunk, retrieve
from evaluation.run_agent_eval import TOP_K, report

HERE = Path(__file__).parent


def to_record(q: Question, passages: list[RetrievedChunk]) -> dict:
    """What /ask would answer without a model, in the shape the scorer reads."""
    generator = ExtractiveGenerator()
    answer = generator.generate(q.question, passages)
    text = answer.text
    if passages:
        # Score the quoted text only: the header and [n] labels must not match a fact
        shown = passages[: generator.max_passages]
        text = "\n".join(p.content[: generator.max_chars] for p in shown)
    return {
        "answer": text,
        "cited": answer.cited,
        "sources": [{"file": p.filename, "page": p.page} for p in passages],
    }


def main() -> int:
    questions = load_questions(HERE / "questions.jsonl")
    with SessionLocal() as session:
        have = set(session.scalars(select(Document.filename)))
        missing = sorted({q.file for q in questions if q.file} - have)
        if missing:
            print(f"Upload these documents first: {', '.join(missing)}")
            return 1
        embedder = get_embedder()
        records = {
            q.id: to_record(q, retrieve(session, embedder, q.question, TOP_K)) for q in questions
        }

    output = io.StringIO()
    with redirect_stdout(output):
        report(questions, records)
    print(output.getvalue())
    path = HERE / "results" / "baseline_ask_64q.txt"
    path.write_text(output.getvalue().lstrip(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
