"""HTTP layer. Thin by design: validation via Pydantic, work via the service layer."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..export.pdf import assessment_to_pdf
from ..schemas import (AssessmentOut, AssessmentSummary, GenerateRequest,
                       QuestionEditRequest, QuestionOut, ReviseRequest)
from ..services import assessment_service as service

router = APIRouter(prefix="/api/assessments", tags=["assessments"])


@router.post("", response_model=AssessmentOut, status_code=201,
             summary="Generate a new assessment")
def create_assessment(payload: GenerateRequest, db: Session = Depends(get_db)):
    return service.create_assessment(db, payload.spec, payload.title)


@router.get("", response_model=list[AssessmentSummary], summary="List assessments")
def list_assessments(db: Session = Depends(get_db)):
    return service.list_assessments(db)


@router.get("/{assessment_id}", response_model=AssessmentOut)
def get_assessment(assessment_id: int, db: Session = Depends(get_db)):
    return service.get_assessment(db, assessment_id)


@router.delete("/{assessment_id}", status_code=204)
def delete_assessment(assessment_id: int, db: Session = Depends(get_db)):
    service.delete_assessment(db, assessment_id)


@router.post("/{assessment_id}/questions/{question_id}/revise",
             response_model=QuestionOut,
             summary="AI-assisted revision of one question from reviewer feedback")
def revise_question(assessment_id: int, question_id: int, payload: ReviseRequest,
                    db: Session = Depends(get_db)):
    return service.revise_question(db, assessment_id, question_id, payload.feedback)


@router.put("/{assessment_id}/questions/{question_id}",
            response_model=QuestionOut,
            summary="Manual edit of one question (re-runs quality checks)")
def edit_question(assessment_id: int, question_id: int, payload: QuestionEditRequest,
                  db: Session = Depends(get_db)):
    return service.edit_question(db, assessment_id, question_id, payload.content)


@router.get("/{assessment_id}/export.pdf",
            summary="Export as PDF. memo=true gives the marker copy (paper + "
                    "memorandum); memo=false gives the student copy (paper only).")
def export_pdf(assessment_id: int, memo: bool = True, db: Session = Depends(get_db)):
    assessment = service.get_assessment(db, assessment_id)
    copy_name = "marker" if memo else "student"
    return Response(
        content=assessment_to_pdf(assessment, include_memo=memo),
        media_type="application/pdf",
        headers={"Content-Disposition":
                 f'attachment; filename="assessment-{assessment_id}-{copy_name}.pdf"'})
