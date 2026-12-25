"""Run the agent over the question set. Results are cached, so re-running resumes.

From the backend folder:  python -m evaluation.run_agent_eval --limit 6
The database must hold exactly the six documents in evaluation/docs (see corpus.py).

The cache file in results/ is named after the model only. A saved answer is reused even
after the prompt, chunking or retrieval changes. For fresh answers, rename that file
first; do not delete it, because the published figures come from it.
"""

import argparse
import json
import sys
import time
import unicodedata
from pathlib import Path

from langchain_core.messages import HumanMessage

from app.agent import ModelError, build_agent
from app.config import settings
from app.db import SessionLocal
from app.embeddings import get_embedder
from app.evaluation import Question, load_questions
from app.generation import cited_numbers, is_refusal
from app.llm import build_chat_model
from app.retrieval import retrieve
from evaluation.corpus import corpus_ready

HERE = Path(__file__).parent
TOP_K = 5


def normalise(text: str) -> str:
    """Ignore case, compatibility forms, dash variants and Arabic-Indic digits."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join("-" if unicodedata.category(c) == "Pd" else c for c in text)
    return "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)


def score(q: Question, record: dict) -> dict:
    answer, sources = record["answer"], record["sources"]
    refused = is_refusal(answer)
    if not q.answerable:
        return {"correct": refused}
    # Quoted document text can contain its own [n], so a record may state its citations
    numbers = set(record["cited"]) if "cited" in record else cited_numbers(answer)
    cited = [sources[n - 1] for n in sorted(numbers) if 1 <= n <= len(sources)]
    text = normalise(answer)
    facts = all(any(normalise(o) in text for o in group) for group in q.must_contain)
    source = any(
        s["file"] in (q.file, *q.also_accept)
        and (not q.pages or s["file"] != q.file or s["page"] in q.pages)
        for s in cited
    )
    return {
        "correct": not refused and facts,
        "refused": refused,
        "right_source": source,
        "citations_ok": bool(numbers) and len(cited) == len(numbers),
    }


def ask(model, session, embedder, q: Question) -> dict:
    def search(query: str):
        return retrieve(session, embedder, query, TOP_K)

    result = build_agent(model, search).invoke({"messages": [HumanMessage(q.question)]})
    messages = result["messages"]
    return {
        "id": q.id,
        "question": q.question,
        "answer": messages[-1].text.strip(),
        "tools": [c for m in messages if m.type == "ai" for c in m.tool_calls],
        "sources": [{"file": p.filename, "page": p.page} for p in result.get("passages", [])],
    }


def report(questions: list[Question], records: dict) -> None:
    done = [(q, score(q, records[q.id])) for q in questions if q.id in records]
    print(f"\nDone: {len(done)} of {len(questions)}")
    for answerable, keys in (
        (True, ("correct", "refused", "right_source", "citations_ok")),
        (False, ("correct",)),
    ):
        group = [s for q, s in done if q.answerable == answerable]
        if group:
            print("Answerable:" if answerable else "Unanswerable (correct = refused):")
            for key in keys:
                print(f"  {key}: {sum(s[key] for s in group)}/{len(group)}")
    wrong = [q.id for q, s in done if not s["correct"]]
    print(f"Check by hand: {', '.join(wrong) or 'none'}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=6, help="new questions this run")
    parser.add_argument("--pause", type=float, default=5, help="seconds between questions")
    args = parser.parse_args()

    model = build_chat_model(settings)
    if model is None:
        print("Set OPENROUTER_API_KEY and OPENROUTER_MODEL in backend/.env")
        return 1
    questions = load_questions(HERE / "questions.jsonl")
    name = settings.openrouter_model.replace("/", "_").replace(":", "_")
    cache = HERE / "results" / f"agent_{name}.jsonl"
    records = {}
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            records[record["id"]] = record

    # Alternate groups so a small run covers unanswerable questions too
    todo = [q for q in questions if q.id not in records]
    yes = [q for q in todo if q.answerable]
    no = [q for q in todo if not q.answerable]
    mixed = []
    while yes or no:
        mixed += yes[:2] + no[:1]
        yes, no = yes[2:], no[1:]

    with SessionLocal() as session:
        if not corpus_ready(session):
            return 1
        embedder = get_embedder()
        failures = 0
        for q in mixed[: max(args.limit, 0)]:
            try:
                record = ask(model, session, embedder, q)
            except ModelError as exc:
                print(f"{q.id}: {exc}")
                failures += 1
                if exc.busy or failures == 3:
                    break
                continue
            records[q.id] = record
            with cache.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"{q.id}: saved")
            time.sleep(args.pause)

    report(questions, records)
    return 0


if __name__ == "__main__":
    sys.exit(main())
