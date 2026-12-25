from pathlib import Path

from evaluation.corpus import DOCUMENTS, corpus_problems

DOCS = Path(__file__).parent.parent / "evaluation" / "docs"


def test_list_matches_docs_folder():
    notes = {"SOURCES.md", "LICENSE-pgvector.txt"}
    assert set(DOCUMENTS) == {p.name for p in DOCS.iterdir()} - notes


def test_exact_set_has_no_problems():
    assert corpus_problems(list(DOCUMENTS)) == []


def test_reports_missing_extra_and_repeated():
    names = [n for n in DOCUMENTS if n != "fraud_detection_readme.md"]
    names += ["cv.pdf", "rag_guide.pdf"]
    assert corpus_problems(names) == [
        "Missing: fraud_detection_readme.md",
        "Not part of the evaluation: cv.pdf",
        "Uploaded more than once: rag_guide.pdf",
    ]
