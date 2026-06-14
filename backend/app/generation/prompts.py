"""Prompt construction for LLM-backed generation.

The assessment-quality rules live here, in one place:
- Bloom's taxonomy band appropriate to the NQF level
- explicit alignment to the stated learning outcome
- marking guidance whose marks sum to the question total
- MCQ craft rules (believable incorrect options, exactly one correct answer)
"""
from __future__ import annotations

import json

from ..schemas import (BLOOM_BY_LEVEL, QUALIFICATION_LABELS, GenerationSpec,
                       QuestionContent, QuestionType)

JSON_SCHEMA_HINT = """Each question object must have exactly these fields:
{
  "question_type": "multiple_choice" | "short_answer" | "essay" | "true_false" | "case_study",
  "question_text": string (the full question; for case_study include the scenario),
  "bloom_level": "remember" | "understand" | "apply" | "analyse" | "evaluate" | "create",
  "marks": integer 1-100,
  "options": [ {"label": "A", "text": string, "is_correct": boolean}, ... ]
             (REQUIRED for multiple_choice with 4 options A-D, and for true_false
              with exactly options A: True, B: False; null for all other types),
  "expected_answer": string (model answer a marker would accept; for MCQ, state the
                     correct option letter and why it is correct),
  "marking_guidance": [ {"criterion": string, "marks": integer}, ... ]
                      (the marks across criteria MUST sum to "marks"),
  "outcome_alignment": string (one sentence: how this question evidences the learning outcome)
}"""

QUALITY_RULES = """Assessment quality rules (non-negotiable):
1. Every question must directly assess the stated learning outcome — no generic trivia.
2. Cognitive demand must match the qualification level: use only the allowed Bloom levels.
3. Question text must be self-contained, unambiguous, and free of trick wording,
   double negatives, and "all/none of the above" options.
4. Incorrect MCQ options must be plausible mistakes a real student would make,
   similar in length and grammar to the correct option, with exactly ONE defensibly
   correct option.
5. Marking guidance must let two different markers award the same marks: concrete,
   observable criteria, with marks that sum exactly to the question total.
6. Mark allocations by question type: multiple_choice and true_false are worth 1-2
   marks; short_answer 3-6 marks; essay and case_study 10-25 marks. Keep short_answer
   questions genuinely short — one focused task, answerable in a few sentences.
7. Use realistic, current examples; prefer South African / higher-education context
   where it helps authenticity.
8. Every field must contain final, polished text ready to hand to a marker. Do all
   calculations and checking BEFORE you write the field. Never include reasoning,
   self-correction or thinking-aloud (e.g. "wait", "recalculating", "actually, let me
   check") inside any field. If unsure of an answer, redesign the question so you are
   sure.
9. Marking guidance may only award marks for things the question explicitly asks the
   student to produce. For multiple_choice and true_false, selecting the correct option
   is the ONLY markable action, so the rubric must be exactly ONE criterion (e.g.
   "Correct option selected") worth the full mark total. Never invent criteria for
   justifications, explanations, or "follow-up components" that the question does not ask
   for. Expected answers should be concise model answers, not exhaustive essays."""


def _spec_block(spec: GenerationSpec) -> str:
    allowed_blooms = ", ".join(BLOOM_BY_LEVEL[spec.qualification_level])
    types = ", ".join(t.value for t in spec.question_types)
    extra = f"\nAdditional instructions from the assessor: {spec.additional_instructions}" \
        if spec.additional_instructions else ""
    return f"""Topic: {spec.topic}
Qualification level: {QUALIFICATION_LABELS[spec.qualification_level]}
Learning outcome to assess: {spec.learning_outcome}
Difficulty within the level: {spec.difficulty.value}
Allowed Bloom levels for this qualification: {allowed_blooms}
Question types to use (mix across these): {types}{extra}"""


def build_generation_prompt(spec: GenerationSpec) -> str:
    """Prompt for generating the whole paper in one call.

    Generating everything in one request lets the model see all of its own
    questions, which is what keeps a paper free of repeats.
    """
    return f"""You are an experienced higher-education assessment designer producing
exam questions for a South African business school.

{_spec_block(spec)}

Write a complete paper of {spec.num_questions} questions. Every question must
test a DIFFERENT concept within the topic — no two questions may cover the
same thing.

{QUALITY_RULES}

{JSON_SCHEMA_HINT}

Respond with ONLY a JSON array of exactly {spec.num_questions} question objects.
No markdown fences, no preamble, no commentary — the first character of your
response must be '[' and the last must be ']'."""


def build_revision_prompt(spec: GenerationSpec, question: QuestionContent,
                          feedback: str) -> str:
    return f"""You are an experienced higher-education assessment designer revising ONE
exam question based on a reviewer's feedback.

Assessment context:
{_spec_block(spec)}

Current question (JSON):
{json.dumps(question.model_dump(mode="json"), indent=2)}

Reviewer feedback to address:
{feedback}

{QUALITY_RULES}

{JSON_SCHEMA_HINT}

Keep the question_type as "{question.question_type.value}" unless the feedback
explicitly asks to change it. Respond with ONLY a single JSON object for the
revised question. No markdown fences, no preamble — the first character must
be '{{' and the last must be '}}'."""


def mock_notice() -> str:
    """Marker shown inside mock-generated questions so nobody mistakes them for real output."""
    return "[Mock — set ANTHROPIC_API_KEY for real questions]"
