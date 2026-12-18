from pathlib import Path

import pytest

from app.evaluation import Question, Result, load_questions, summarise

QUESTIONS_FILE = Path(__file__).resolve().parents[1] / "evaluation" / "questions.jsonl"


def q(id_, lang="en", answerable=True):
    return Question(id_, "text", lang, answerable, "f.pdf" if answerable else None, (1,))


def result(id_, rank, score, lang="en", answerable=True):
    return Result(q(id_, lang, answerable), rank, score, "f.pdf", 1)


def test_real_question_file_is_well_formed():
    questions = load_questions(QUESTIONS_FILE)
    assert len({x.id for x in questions}) == len(questions)
    assert {x.lang for x in questions} == {"en", "ar"}
    assert any(x.answerable for x in questions) and any(not x.answerable for x in questions)
    for x in questions:
        assert x.question.strip()
        if x.answerable:
            assert x.file
            if x.file.endswith(".pdf"):
                assert x.pages  # PDF questions name the page that holds the answer


def test_load_questions_parses_lines_and_skips_blanks(tmp_path):
    path = tmp_path / "q.jsonl"
    path.write_text(
        '{"id":"a","question":"Q?","lang":"en","answerable":true,"file":"f.txt","pages":[2]}\n\n'
        '{"id":"b","question":"Z?","lang":"ar","answerable":false}\n',
        encoding="utf-8",
    )
    first, second = load_questions(path)
    assert first == Question("a", "Q?", "en", True, "f.txt", (2,))
    assert second.file is None and second.pages == ()


@pytest.mark.parametrize(
    "line",
    [
        '{"id":"a","question":"Q?","lang":"en"}',
        '{"id":"a","question":"Q?","lang":"en","answerable":true}',
    ],
)
def test_load_questions_rejects_bad_lines(tmp_path, line):
    path = tmp_path / "q.jsonl"
    path.write_text(line, encoding="utf-8")
    with pytest.raises(ValueError):
        load_questions(path)


def test_summary_hit_rates_overall_and_by_language():
    results = [
        result("a", 1, 0.86),
        result("b", 3, 0.82),
        result("c", None, 0.78, lang="ar"),
        result("d", 2, 0.83, lang="ar"),
    ]
    s = summarise(results)
    assert s["n_answerable"] == 4
    assert s["hit_rate"] == {1: 0.25, 3: 0.75}
    assert s["hit_rate_by_lang"]["en"] == {1: 0.5, 3: 1.0}
    assert s["hit_rate_by_lang"]["ar"] == {1: 0.0, 3: 0.5}


def test_summary_score_spread_and_separability():
    results = [
        result("a", 1, 0.86),
        result("b", None, 0.78),  # a miss still counts toward answerable scores
        result("u", None, 0.80, answerable=False),
        result("v", None, 0.74, answerable=False),
    ]
    s = summarise(results)
    assert s["answerable_top_score"] == {"min": 0.78, "mean": pytest.approx(0.82), "max": 0.86}
    assert s["unanswerable_top_score"]["max"] == 0.80
    assert s["scores_separable"] is False  # 0.78 (answerable) < 0.80 (unanswerable)


def test_scores_separable_when_ranges_do_not_overlap():
    results = [result("a", 1, 0.85), result("u", None, 0.77, answerable=False)]
    assert summarise(results)["scores_separable"] is True


def test_summary_without_unanswerable_questions():
    s = summarise([result("a", 1, 0.85)])
    assert s["unanswerable_top_score"] is None and s["scores_separable"] is None
    assert s["n_unanswerable"] == 0


def test_summary_of_nothing_does_not_crash():
    s = summarise([])
    assert s["hit_rate"] == {1: None, 3: None}


def test_load_questions_parses_richer_answer_labels(tmp_path):
    path = tmp_path / "q.jsonl"
    path.write_text(
        (
            '{"id":"a","question":"Q?","lang":"en","answerable":true,'
            '"file":"guide.pdf","pages":[2],'
            '"must_contain":[["1997"],["Chellappa","شيلابا"]],'
            '"also_accept":["other.md"]}\n'
        ),
        encoding="utf-8",
    )

    [question] = load_questions(path)

    assert question.must_contain == (("1997",), ("Chellappa", "شيلابا"))
    assert question.also_accept == ("other.md",)


def test_load_questions_defaults_richer_labels(tmp_path):
    path = tmp_path / "q.jsonl"
    path.write_text(
        '{"id":"a","question":"Q?","lang":"en","answerable":false}\n',
        encoding="utf-8",
    )

    [question] = load_questions(path)

    assert question.must_contain == ()
    assert question.also_accept == ()