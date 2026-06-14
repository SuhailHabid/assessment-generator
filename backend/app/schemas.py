"""Pydantic schemas: the single source of truth.

These models are shared by the API layer, the service layer, and the
generation providers, which keeps the structured output format consistent
no matter which provider (LLM or mock) produced it.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import get_settings

MAX_QUESTIONS = get_settings().max_questions


# Enumerations

class QuestionType(str, Enum):
    MULTIPLE_CHOICE = "multiple_choice"
    SHORT_ANSWER = "short_answer"
    ESSAY = "essay"
    TRUE_FALSE = "true_false"
    CASE_STUDY = "case_study"


class Difficulty(str, Enum):
    INTRODUCTORY = "introductory"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class QualificationLevel(str, Enum):
    """South African NQF levels relevant to higher education."""

    NQF5 = "nqf5"   # Higher Certificate
    NQF6 = "nqf6"   # Diploma / Advanced Certificate
    NQF7 = "nqf7"   # Bachelor's Degree / Advanced Diploma
    NQF8 = "nqf8"   # Honours / Postgraduate Diploma
    NQF9 = "nqf9"   # Master's Degree
    NQF10 = "nqf10" # Doctoral Degree


QUALIFICATION_LABELS: dict[QualificationLevel, str] = {
    QualificationLevel.NQF5: "NQF 5 — Higher Certificate",
    QualificationLevel.NQF6: "NQF 6 — Diploma / Advanced Certificate",
    QualificationLevel.NQF7: "NQF 7 — Bachelor's Degree",
    QualificationLevel.NQF8: "NQF 8 — Honours / PG Diploma",
    QualificationLevel.NQF9: "NQF 9 — Master's Degree",
    QualificationLevel.NQF10: "NQF 10 — Doctorate",
}

QUESTION_TYPE_LABELS: dict[QuestionType, str] = {
    QuestionType.MULTIPLE_CHOICE: "Multiple choice",
    QuestionType.SHORT_ANSWER: "Short answer",
    QuestionType.ESSAY: "Essay",
    QuestionType.TRUE_FALSE: "True / False",
    QuestionType.CASE_STUDY: "Case study",
}

# Order question types appear in a paper: objective questions first,
# long-form last — matching standard exam paper structure.
QUESTION_TYPE_ORDER: dict[QuestionType, int] = {
    QuestionType.TRUE_FALSE: 0,
    QuestionType.MULTIPLE_CHOICE: 1,
    QuestionType.SHORT_ANSWER: 2,
    QuestionType.ESSAY: 3,
    QuestionType.CASE_STUDY: 4,
}

# Bloom bands per NQF level — derived from SAQA's NQF level descriptors,
# which define increasing cognitive complexity from NQF 5 (foundational recall
# and application) through NQF 10 (original knowledge creation).
BLOOM_BY_LEVEL: dict[QualificationLevel, list[str]] = {
    QualificationLevel.NQF5: ["remember", "understand", "apply"],
    QualificationLevel.NQF6: ["understand", "apply", "analyse"],
    QualificationLevel.NQF7: ["apply", "analyse", "evaluate"],
    QualificationLevel.NQF8: ["analyse", "evaluate", "create"],
    QualificationLevel.NQF9: ["analyse", "evaluate", "create"],
    QualificationLevel.NQF10: ["evaluate", "create"],
}


# ---------------------------------------------------------------------------
# Generation input
# ---------------------------------------------------------------------------

class GenerationSpec(BaseModel):
    """User-supplied parameters that drive question generation."""

    topic: str = Field(..., min_length=3, max_length=200,
                       description="Subject matter, e.g. 'Working capital management'")
    qualification_level: QualificationLevel
    learning_outcome: str = Field(
        ..., min_length=10, max_length=500,
        description="The learning outcome questions must assess, "
                    "e.g. 'Evaluate short-term financing decisions'.")
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    question_types: list[QuestionType] = Field(
        default=[QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER],
        min_length=1, max_length=5)
    num_questions: int = Field(default=5, ge=1, le=MAX_QUESTIONS)
    additional_instructions: Optional[str] = Field(
        default=None, max_length=500,
        description="Optional extra guidance, e.g. 'Use SA business examples'.")

    @field_validator("topic", "learning_outcome", "additional_instructions")
    @classmethod
    def strip_whitespace(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() if isinstance(v, str) else v

    @field_validator("question_types")
    @classmethod
    def dedupe_types(cls, v: list[QuestionType]) -> list[QuestionType]:
        seen: list[QuestionType] = []
        for t in v:
            if t not in seen:
                seen.append(t)
        return seen


# ---------------------------------------------------------------------------
# Question structure
# ---------------------------------------------------------------------------

class MCQOption(BaseModel):
    label: str = Field(..., pattern=r"^[A-F]$")
    text: str = Field(..., min_length=1)
    is_correct: bool = False


class MarkingCriterion(BaseModel):
    """One row of a marking rubric / memorandum."""

    criterion: str = Field(..., min_length=3)
    marks: int = Field(..., ge=0)


class QuestionContent(BaseModel):
    """The provider-agnostic structured representation of one question.

    This is the exact JSON shape we instruct the LLM to produce, and the
    shape the mock provider produces, so everything downstream (quality
    checks, persistence, export, UI) is provider-independent.
    """

    question_type: QuestionType
    question_text: str = Field(..., min_length=10)
    bloom_level: str = Field(..., description="remember|understand|apply|analyse|evaluate|create")
    marks: int = Field(..., ge=1, le=100)
    options: Optional[list[MCQOption]] = Field(
        default=None, description="Required for multiple_choice and true_false")
    expected_answer: str = Field(
        ..., min_length=1,
        description="Model answer for the marker (the correct option for MCQ).")
    marking_guidance: list[MarkingCriterion] = Field(
        default_factory=list,
        description="Rubric rows; marks should sum to the question total.")
    outcome_alignment: str = Field(
        ..., min_length=5,
        description="One sentence explaining how this question assesses the learning outcome.")

    @field_validator("bloom_level")
    @classmethod
    def normalise_bloom(cls, v: str) -> str:
        v = v.strip().lower().replace("analyze", "analyse")
        allowed = {"remember", "understand", "apply", "analyse", "evaluate", "create"}
        if v not in allowed:
            raise ValueError(f"bloom_level must be one of {sorted(allowed)}")
        return v

    @model_validator(mode="after")
    def check_structure(self) -> "QuestionContent":
        if self.question_type == QuestionType.TRUE_FALSE:
            if not self.options or len(self.options) != 2:
                raise ValueError("true_false requires exactly 2 options")
        elif self.question_type == QuestionType.MULTIPLE_CHOICE:
            if not self.options or len(self.options) < 2:
                raise ValueError("multiple_choice requires at least 2 options")
            correct = [o for o in self.options if o.is_correct]
            if len(correct) != 1:
                raise ValueError("Exactly one option must be marked correct")
        # The marking must always add up. This is a hard rule, not a warning:
        # a question whose rubric does not sum to its mark total can never be
        # saved, displayed, or exported.
        if self.marking_guidance:
            total = sum(c.marks for c in self.marking_guidance)
            if total != self.marks:
                raise ValueError(
                    f"marking_guidance sums to {total} but the question is worth "
                    f"{self.marks} marks — these must be equal")
        return self


class QualityFlag(BaseModel):
    severity: str = Field(..., pattern=r"^(warning|error)$")
    code: str
    message: str


class QualityReport(BaseModel):
    score: int = Field(..., ge=0, le=100)
    flags: list[QualityFlag] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API resources
# ---------------------------------------------------------------------------

class QuestionOut(BaseModel):
    id: int
    position: int
    version: int
    content: QuestionContent
    quality: QualityReport

    model_config = {"from_attributes": True}


class AssessmentOut(BaseModel):
    id: int
    title: str
    spec: GenerationSpec
    provider: str
    model: Optional[str]
    created_at: datetime
    updated_at: datetime
    total_marks: int
    questions: list[QuestionOut]


class AssessmentSummary(BaseModel):
    id: int
    title: str
    topic: str
    qualification_level: QualificationLevel
    difficulty: Difficulty
    num_questions: int
    total_marks: int
    created_at: datetime


class GenerateRequest(BaseModel):
    spec: GenerationSpec
    title: Optional[str] = Field(default=None, max_length=200)


class ReviseRequest(BaseModel):
    feedback: str = Field(
        ..., min_length=5, max_length=1000,
        description="Reviewer feedback, e.g. 'Option B is too obviously wrong; make the "
                    "scenario about a Durban retailer'.")


class QuestionEditRequest(BaseModel):
    """Manual (non-AI) edit of a question by the user."""

    content: QuestionContent


class MetaOut(BaseModel):
    provider: str
    model: Optional[str]
    max_questions: int
    question_types: list[dict]
    qualification_levels: list[dict]
    difficulties: list[str]
