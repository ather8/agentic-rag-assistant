"""The documents an evaluation run needs: these six, once each, and nothing else.

Retrieval searches the whole database, so another upload changes the results.
Only filenames are compared, not file contents.
"""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document

DOCUMENTS = (
    "ar_artificial_intelligence.pdf",
    "ar_cloud_computing.pdf",
    "fastapi_handling_errors.md",
    "fraud_detection_readme.md",
    "pgvector_readme.md",
    "rag_guide.pdf",
)


def corpus_problems(filenames: list[str]) -> list[str]:
    """What stops this database from being used. Empty when it matches."""
    have = Counter(filenames)
    missing = [name for name in DOCUMENTS if name not in have]
    extra = sorted(name for name in have if name not in DOCUMENTS)
    repeated = [name for name in DOCUMENTS if have[name] > 1]
    groups = (
        ("Missing", missing),
        ("Not part of the evaluation", extra),
        ("Uploaded more than once", repeated),
    )
    return [f"{label}: {', '.join(names)}" for label, names in groups if names]


def corpus_ready(session: Session) -> bool:
    """Print any problems and say whether the run can go ahead."""
    problems = corpus_problems(list(session.scalars(select(Document.filename))))
    if problems:
        print("The database must hold exactly the files in evaluation/docs:")
        for line in problems:
            print(f"  {line}")
    return not problems
