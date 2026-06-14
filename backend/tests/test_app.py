"""Tests run against the mock provider (deterministic, no API key, no cost)."""
import os
import sys

os.environ["ANTHROPIC_API_KEY"] = "" # force mock provider; overrides .env file
os.environ["DATABASE_URL"] = "sqlite:///./test_assessments.db"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from app.generation.quality import evaluate_question
from app.main import app
from app.schemas import (GenerationSpec, MarkingCriterion, MCQOption,
                         QuestionContent, QuestionType)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    if os.path.exists("./test_assessments.db"):
        os.remove("./test_assessments.db")


SPEC = {
    "topic": "Working capital management",
    "qualification_level": "nqf7",
    "learning_outcome": "Evaluate short-term financing decisions in a business context",
    "difficulty": "intermediate",
    "question_types": ["multiple_choice", "short_answer", "essay"],
    "num_questions": 4,
}


# Quality checker

def _spec() -> GenerationSpec:
    return GenerationSpec.model_validate(SPEC)


def _mcq(**overrides) -> QuestionContent:
    base = dict(
        question_type=QuestionType.MULTIPLE_CHOICE,
        question_text="Which technique best evaluates short-term financing for working capital?",
        bloom_level="evaluate",
        marks=2,
        options=[
            MCQOption(label="A", text="Cash conversion cycle analysis", is_correct=True),
            MCQOption(label="B", text="Straight-line depreciation"),
            MCQOption(label="C", text="Dividend discount modelling"),
            MCQOption(label="D", text="CAPM beta estimation"),
        ],
        expected_answer="A — it directly measures short-term liquidity efficiency.",
        marking_guidance=[MarkingCriterion(criterion="Correct option", marks=2)],
        outcome_alignment="Requires evaluating short-term financing options.",
    )
    base.update(overrides)
    return QuestionContent.model_validate(base)


def test_clean_question_scores_high():
    report = evaluate_question(_mcq(), _spec())
    assert report.score >= 80
    assert not [f for f in report.flags if f.severity == "error"]


def test_rubric_sum_mismatch_is_rejected():
    # A rubric that does not sum to the question total is invalid by
    # definition — it cannot even be constructed, let alone displayed.
    with pytest.raises(ValueError):
        _mcq(marking_guidance=[MarkingCriterion(criterion="Correct option", marks=5)])


def test_bloom_outside_nqf_band_is_flagged():
    low = _mcq(bloom_level="remember", marks=1,
               marking_guidance=[MarkingCriterion(criterion="Correct option", marks=1)])
    report = evaluate_question(low, _spec())   # NQF7 band: apply/analyse/evaluate
    assert any(f.code == "bloom_mismatch" for f in report.flags)


def test_misaligned_question_is_flagged():
    off_topic = _mcq(
        question_text="Which planet in our solar system has the strongest magnetic field?",
        outcome_alignment="It checks general scientific knowledge thoroughly.")
    report = evaluate_question(off_topic, _spec())
    assert any(f.code == "alignment" for f in report.flags)


def test_choice_question_rubric_must_match_what_is_asked():
    # 4-mark MCQ whose rubric pays for an explanation the stem never requests
    padded = _mcq(
        marks=4,
        marking_guidance=[
            MarkingCriterion(criterion="Correct option selected", marks=1),
            MarkingCriterion(criterion="Written justification identifies two factors", marks=3),
        ])
    report = evaluate_question(padded, _spec())
    assert any(f.code == "rubric_unrequested" and f.severity == "error"
               for f in report.flags)
    assert any(f.code == "marks_vs_demand" for f in report.flags)


def test_draft_reasoning_in_answer_is_an_error():
    leaked = _mcq(expected_answer="(a) 54.0 — wait, recalculating: the average is "
                                  "40.0, so the output is {'STU003': 40.0}.")
    report = evaluate_question(leaked, _spec())
    assert any(f.code == "draft_language" and f.severity == "error"
               for f in report.flags)


def test_duplicate_stems_are_flagged():
    from app.generation.quality import flag_duplicates
    q1 = _mcq()
    q2 = _mcq(question_text="Which technique best evaluates short-term "
                            "financing for working capital management?")
    flags = flag_duplicates([q1, q2], _spec())
    assert 1 in flags and flags[1].code == "possible_duplicate"


def test_identical_questions_are_removed():
    from app.generation.quality import drop_exact_duplicates
    q1 = _mcq()
    q2 = _mcq()  # same text, differing only in case and whitespace
    q2.question_text = "  " + q2.question_text.upper()
    q3 = _mcq(question_text="A completely different question about cash flow cycles?")
    kept = drop_exact_duplicates([q1, q2, q3])
    assert len(kept) == 2
    assert kept[0] is q1 and kept[1] is q3


def test_mcq_requires_exactly_one_correct_option():
    with pytest.raises(ValueError):
        _mcq(options=[
            MCQOption(label="A", text="First", is_correct=True),
            MCQOption(label="B", text="Second", is_correct=True),
            MCQOption(label="C", text="Third"),
        ])


# API end-to-end (mock provider)

def test_full_lifecycle(client):
    # Generate
    res = client.post("/api/assessments", json={"spec": SPEC, "title": "WCM Test Paper"})
    assert res.status_code == 201, res.text
    assessment = res.json()
    assert len(assessment["questions"]) == 4
    assert assessment["provider"] == "mock"
    assert assessment["total_marks"] > 0
    aid = assessment["id"]
    qid = assessment["questions"][0]["id"]

    # List + get
    assert any(a["id"] == aid for a in client.get("/api/assessments").json())
    assert client.get(f"/api/assessments/{aid}").status_code == 200

    # Revise with feedback bumps the version and keeps valid structure
    res = client.post(f"/api/assessments/{aid}/questions/{qid}/revise",
                      json={"feedback": "Make the scenario about a Durban retailer."})
    assert res.status_code == 200, res.text
    assert res.json()["version"] == 2

    # Manual edits are validated too: a rubric that doesn't sum to the
    # question total is rejected outright (422), never saved or shown.
    content = res.json()["content"]
    content["marks"] = 9
    content["marking_guidance"] = [{"criterion": "Correct option", "marks": 2}]
    res = client.put(f"/api/assessments/{aid}/questions/{qid}", json={"content": content})
    assert res.status_code == 422

    # A consistent edit is accepted and re-checked
    content["marking_guidance"] = [{"criterion": "Correct option", "marks": 9}]
    res = client.put(f"/api/assessments/{aid}/questions/{qid}", json={"content": content})
    assert res.status_code == 200

    # Export: a valid, non-trivial PDF
    pdf = client.get(f"/api/assessments/{aid}/export.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
    assert len(pdf.content) > 2000

    # Delete
    assert client.delete(f"/api/assessments/{aid}").status_code == 204
    assert client.get(f"/api/assessments/{aid}").status_code == 404


def test_paper_orders_question_types(client):
    spec = dict(SPEC, question_types=["essay", "true_false", "short_answer",
                                      "multiple_choice"], num_questions=8)
    res = client.post("/api/assessments", json={"spec": spec})
    assert res.status_code == 201
    types = [q["content"]["question_type"] for q in res.json()["questions"]]
    order = {"true_false": 0, "multiple_choice": 1, "short_answer": 2,
             "essay": 3, "case_study": 4}
    assert types == sorted(types, key=lambda t: order[t])
    client.delete(f"/api/assessments/{res.json()['id']}")


def test_validation_rejects_bad_spec(client):
    bad = dict(SPEC, num_questions=99)
    assert client.post("/api/assessments", json={"spec": bad}).status_code == 422
    empty_topic = dict(SPEC, topic=" ")
    assert client.post("/api/assessments", json={"spec": empty_topic}).status_code == 422


def test_meta_endpoint(client):
    meta = client.get("/api/meta").json()
    assert meta["provider"] == "mock"
    assert len(meta["qualification_levels"]) == 6
    assert meta["max_questions"] == 20
