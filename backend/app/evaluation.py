import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from app.embeddings import Embedder


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    lang: str  # "en" or "ar": the language the question is written in
    answerable: bool
    file: str | None = None  # document that holds the answer
    pages: tuple[int, ...] = ()  # accepted pages (empty = any page)
    must_contain: tuple[tuple[str, ...], ...] = ()
    also_accept: tuple[str, ...] = ()


@dataclass(frozen=True)
class Result:
    question: Question
    hit_rank: int | None  # 1-based rank of the first correct chunk, None if not retrieved
    top_score: float | None  # similarity of the best chunk, whatever it was
    top_file: str | None
    top_page: int | None


def load_questions(path: Path) -> list[Question]:
    """Read a JSON Lines file, one question per line."""
    questions = []
    for line_no, line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        if not line.strip():
            continue

        data = json.loads(line)
        for key in ("id", "question", "lang", "answerable"):
            if key not in data:
                raise ValueError(f"{path.name} line {line_no}: missing '{key}'")

        if data["answerable"] and not data.get("file"):
            raise ValueError(
                f"{path.name} line {line_no}: answerable question needs 'file'"
            )

        must_contain = tuple(
            tuple(str(option) for option in group)
            for group in data.get("must_contain", [])
        )
        also_accept = tuple(str(filename) for filename in data.get("also_accept", []))

        questions.append(
            Question(
                id=data["id"],
                question=data["question"],
                lang=data["lang"],
                answerable=data["answerable"],
                file=data.get("file"),
                pages=tuple(data.get("pages", [])),
                must_contain=must_contain,
                also_accept=also_accept,
            )
        )

    return questions


def evaluate(
    session: "Session", embedder: "Embedder", questions: list[Question], top_k: int = 5
) -> list[Result]:
    from app.retrieval import retrieve

    results = []
    for q in questions:
        retrieved = retrieve(session, embedder, q.question, top_k)
        hit_rank = None
        if q.answerable:
            for rank, chunk in enumerate(retrieved, start=1):
                accepted_files = (q.file, *q.also_accept)
                if chunk.filename in accepted_files and (
                    not q.pages
                    or chunk.filename != q.file
                    or chunk.page in q.pages
                ):
                    hit_rank = rank
                    break
        best = retrieved[0] if retrieved else None
        results.append(
            Result(
                question=q,
                hit_rank=hit_rank,
                top_score=best.score if best else None,
                top_file=best.filename if best else None,
                top_page=best.page if best else None,
            )
        )
    return results


def _hit_rate(results: list[Result], k: int) -> float | None:
    if not results:
        return None
    return sum(1 for r in results if r.hit_rank is not None and r.hit_rank <= k) / len(results)


def _score_stats(results: list[Result]) -> dict[str, float] | None:
    scores = [r.top_score for r in results if r.top_score is not None]
    if not scores:
        return None
    return {"min": min(scores), "mean": sum(scores) / len(scores), "max": max(scores)}


def summarise(results: list[Result], ks: tuple[int, ...] = (1, 3)) -> dict:
    """Retrieval hit rates plus the spread of top scores for answerable vs unanswerable questions.

    Deliberately no recommended cutoff: `scores_separable` only says whether one exists
    on this question set.
    """
    answerable = [r for r in results if r.question.answerable]
    unanswerable = [r for r in results if not r.question.answerable]
    answerable_stats = _score_stats(answerable)
    unanswerable_stats = _score_stats(unanswerable)
    return {
        "n_answerable": len(answerable),
        "n_unanswerable": len(unanswerable),
        "hit_rate": {k: _hit_rate(answerable, k) for k in ks},
        "hit_rate_by_lang": {
            lang: {k: _hit_rate([r for r in answerable if r.question.lang == lang], k) for k in ks}
            for lang in sorted({r.question.lang for r in answerable})
        },
        "answerable_top_score": answerable_stats,
        "unanswerable_top_score": unanswerable_stats,
        "scores_separable": (
            answerable_stats["min"] > unanswerable_stats["max"]
            if answerable_stats and unanswerable_stats
            else None
        ),
    }