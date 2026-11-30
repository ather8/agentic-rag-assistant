"""Run the retrieval evaluation against the documents already in your database.

From the backend folder:  python -m evaluation.run_eval
Upload evaluation/docs/rag_guide.pdf first (POST /documents).
"""

import sys
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.embeddings import get_embedder
from app.evaluation import evaluate, load_questions, summarise
from app.models import Document

TOP_K = 5


def fmt(value: float | None) -> str:
    return "  -  " if value is None else f"{value:.3f}"


def main() -> int:
    questions = load_questions(Path(__file__).parent / "questions.jsonl")
    with SessionLocal() as session:
        have = set(session.scalars(select(Document.filename)))
        missing = sorted({q.file for q in questions if q.file} - have)
        if missing:
            print(f"Upload these documents first (POST /documents): {', '.join(missing)}")
            return 1
        results = evaluate(session, get_embedder(), questions, TOP_K)

    print(f"{'id':<5}{'lang':<5}{'answerable':<11}{'rank':<6}{'top score':<10}top source")
    for r in results:
        rank = "-" if r.hit_rank is None else str(r.hit_rank)
        source = f"{r.top_file} p.{r.top_page}" if r.top_file else "-"
        print(
            f"{r.question.id:<5}{r.question.lang:<5}{str(r.question.answerable):<11}"
            f"{rank:<6}{fmt(r.top_score):<10}{source}"
        )

    s = summarise(results)
    print(f"\nAnswerable: {s['n_answerable']}   Unanswerable: {s['n_unanswerable']}")
    for k, rate in s["hit_rate"].items():
        print(f"hit@{k}: {fmt(rate)}")
    for lang, rates in s["hit_rate_by_lang"].items():
        print(f"  {lang}: " + "  ".join(f"hit@{k} {fmt(v)}" for k, v in rates.items()))
    for name in ("answerable_top_score", "unanswerable_top_score"):
        st = s[name]
        if st:
            print(f"{name}: min {fmt(st['min'])}  mean {fmt(st['mean'])}  max {fmt(st['max'])}")
    print(f"One score cutoff separates answerable from unanswerable: {s['scores_separable']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())