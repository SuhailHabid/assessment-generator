"""Application logic: orchestrates generation, quality checks and persistence.

Routers stay thin (HTTP concerns only); providers stay dumb (content only);
this layer owns the workflow in between.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..database import AssessmentRow, QuestionRow, utcnow
from ..generation import GenerationError, get_provider
from ..generation.quality import (drop_exact_duplicates, evaluate_question,
                                  flag_duplicates)
from ..schemas import (AssessmentOut, AssessmentSummary, GenerationSpec,
                       QUESTION_TYPE_ORDER, QuestionContent, QuestionOut)


def _question_out(row: QuestionRow) -> QuestionOut:
    return QuestionOut(
        id=row.id, position=row.position, version=row.version,
        content=QuestionContent.model_validate(row.content),
        quality=row.quality,
    )


def _assessment_out(row: AssessmentRow) -> AssessmentOut:
    questions = [_question_out(q) for q in row.questions]
    return AssessmentOut(
        id=row.id, title=row.title,
        spec=GenerationSpec.model_validate(row.spec),
        provider=row.provider, model=row.model,
        created_at=row.created_at, updated_at=row.updated_at,
        total_marks=sum(q.content.marks for q in questions),
        questions=questions,
    )


def create_assessment(db: Session, spec: GenerationSpec, title: str | None) -> AssessmentOut:
    provider = get_provider()
    try:
        contents = provider.generate(spec)
    except GenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    # Identical questions must never appear on one paper. The single-call
    # prompt makes duplicates unlikely (the model sees its whole paper);
    # this is the guarantee in case one slips through anyway.
    contents = drop_exact_duplicates(contents)

    # Arrange the paper like a real exam: objective questions first,
    # long-form last. Stable sort keeps generation order within each type.
    contents.sort(key=lambda c: QUESTION_TYPE_ORDER[c.question_type])

    row = AssessmentRow(
        title=title or f"{spec.topic} — {spec.qualification_level.value.upper()}",
        spec=spec.model_dump(mode="json"),
        provider=provider.name,
        model=provider.model,
    )
    duplicate_flags = flag_duplicates(contents, spec)
    for i, content in enumerate(contents, start=1):
        quality = evaluate_question(content, spec)
        if (i - 1) in duplicate_flags:
            quality.flags.append(duplicate_flags[i - 1])
        row.questions.append(QuestionRow(
            position=i, version=1,
            content=content.model_dump(mode="json"),
            quality=quality.model_dump(mode="json"),
        ))
    db.add(row)
    db.commit()
    db.refresh(row)
    return _assessment_out(row)


def list_assessments(db: Session) -> list[AssessmentSummary]:
    rows = db.query(AssessmentRow).order_by(AssessmentRow.created_at.desc()).all()
    out = []
    for row in rows:
        spec = GenerationSpec.model_validate(row.spec)
        out.append(
                AssessmentSummary(
                id=row.id, title=row.title, topic=spec.topic,
                qualification_level=spec.qualification_level,
                difficulty=spec.difficulty,
                num_questions=len(row.questions),
                total_marks=sum(q.content.get("marks", 0) for q in row.questions),
                created_at=row.created_at,
            )
        )
    return out


def get_assessment_row(db: Session, assessment_id: int) -> AssessmentRow:
    row = db.get(AssessmentRow, assessment_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Assessment {assessment_id} not found.")
    return row


def get_assessment(db: Session, assessment_id: int) -> AssessmentOut:
    return _assessment_out(get_assessment_row(db, assessment_id))


def delete_assessment(db: Session, assessment_id: int) -> None:
    db.delete(get_assessment_row(db, assessment_id))
    db.commit()


def _get_question_row(db: Session, assessment_id: int, question_id: int) -> QuestionRow:
    row = db.get(QuestionRow, question_id)
    if row is None or row.assessment_id != assessment_id:
        raise HTTPException(status_code=404,
                            detail=f"Question {question_id} not found on assessment {assessment_id}.")
    return row


def _save_question(db: Session, assessment: AssessmentRow, question: QuestionRow,
                   content: QuestionContent, spec: GenerationSpec) -> QuestionOut:
    question.content = content.model_dump(mode="json")
    question.quality = evaluate_question(content, spec).model_dump(mode="json")
    question.version += 1
    assessment.updated_at = utcnow()
    db.commit()
    db.refresh(question)
    return _question_out(question)


def revise_question(db: Session, assessment_id: int, question_id: int,
                    feedback: str) -> QuestionOut:
    """Regenerate one question against reviewer feedback."""
    assessment = get_assessment_row(db, assessment_id)
    question = _get_question_row(db, assessment_id, question_id)
    spec = GenerationSpec.model_validate(assessment.spec)
    current = QuestionContent.model_validate(question.content)

    provider = get_provider()
    try:
        revised = provider.revise(spec, current, feedback)
    except GenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return _save_question(db, assessment, question, revised, spec)


def edit_question(db: Session, assessment_id: int, question_id: int,
                  content: QuestionContent) -> QuestionOut:
    """Manual edit by the user; re-runs quality checks on the new content."""
    assessment = get_assessment_row(db, assessment_id)
    question = _get_question_row(db, assessment_id, question_id)
    spec = GenerationSpec.model_validate(assessment.spec)
    return _save_question(db, assessment, question, content, spec)
