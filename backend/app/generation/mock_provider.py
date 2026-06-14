"""Template-based mock provider — runs with no API key and no cost.

Useful for demos, onboarding, and tests. Output is watermarked so it
can't be mistaken for real content. Tests are deterministic because
the mock always produces the same output for the same input.
"""
from __future__ import annotations

import itertools

from ..schemas import (BLOOM_BY_LEVEL, GenerationSpec, MarkingCriterion,
                       MCQOption, QuestionContent, QuestionType)
from .base import GenerationProvider
from .prompts import mock_notice

_BLOOM_VERBS = {
    "remember": "identify",
    "understand": "explain",
    "apply": "apply",
    "analyse": "analyse",
    "evaluate": "evaluate",
    "create": "propose",
}


class MockProvider(GenerationProvider):
    name = "mock"
    model = None

    def generate(self, spec: GenerationSpec) -> list[QuestionContent]:
        type_cycle = itertools.cycle(spec.question_types)
        bloom_cycle = itertools.cycle(BLOOM_BY_LEVEL[spec.qualification_level])
        return [
            self._build(spec, next(type_cycle), next(bloom_cycle), i + 1)
            for i in range(spec.num_questions)
        ]

    def revise(self, spec: GenerationSpec, question: QuestionContent,
               feedback: str) -> QuestionContent:
        revised = question.model_copy(deep=True)
        revised.question_text = (
            f"{question.question_text}\n\n[Revised in response to reviewer feedback: "
            f'"{feedback}"]')
        return revised

    # -- templates -----------------------------------------------------------

    def _build(self, spec: GenerationSpec, qtype: QuestionType, bloom: str,
               n: int) -> QuestionContent:
        topic, outcome = spec.topic, spec.learning_outcome
        notice = mock_notice()
        alignment = (f"Assesses the outcome '{outcome}' at the {bloom} level "
                     f"of Bloom's taxonomy.")
        verb = _BLOOM_VERBS.get(bloom, "discuss")

        if qtype == QuestionType.MULTIPLE_CHOICE:
            return QuestionContent(
                question_type=qtype, bloom_level=bloom, marks=2,
                question_text=f"{notice} Q{n}: which option best helps to {verb} {topic}?",
                options=[
                    MCQOption(label="A", text=f"A correct statement about {topic}.", is_correct=True),
                    MCQOption(label="B", text=f"A common misconception about {topic}."),
                    MCQOption(label="C", text=f"A plausible but incorrect claim about {topic}."),
                    MCQOption(label="D", text=f"An unrelated statement that mentions {topic}."),
                ],
                expected_answer="A — it is the only option consistent with the core principle.",
                marking_guidance=[MarkingCriterion(criterion="Correct option selected", marks=2)],
                outcome_alignment=alignment,
            )

        if qtype == QuestionType.TRUE_FALSE:
            return QuestionContent(
                question_type=qtype, bloom_level=bloom, marks=1,
                question_text=f"{notice} Q{n} — true or false: you can use {topic} to {verb} the outcome '{outcome}'.",
                options=[
                    MCQOption(label="A", text="True", is_correct=True),
                    MCQOption(label="B", text="False"),
                ],
                expected_answer="A (True) — with a one-line justification.",
                marking_guidance=[MarkingCriterion(criterion="Correct judgement", marks=1)],
                outcome_alignment=alignment,
            )

        if qtype == QuestionType.SHORT_ANSWER:
            return QuestionContent(
                question_type=qtype, bloom_level=bloom, marks=5,
                question_text=f"{notice} {verb.capitalize()} the application of {topic} in a realistic organisational scenario.",
                expected_answer=(f"A focused paragraph using {topic} to {verb} a "
                                 f"concrete scenario, linking it to '{outcome}'."),
                marking_guidance=[
                    MarkingCriterion(criterion="Accurate definition of the concept", marks=2),
                    MarkingCriterion(criterion="Application to a realistic scenario", marks=2),
                    MarkingCriterion(criterion="Explicit link to the learning outcome", marks=1),
                ],
                outcome_alignment=alignment,
            )

        if qtype == QuestionType.CASE_STUDY:
            return QuestionContent(
                question_type=qtype, bloom_level=bloom, marks=15,
                question_text=(f"{notice} Case {n}: A mid-sized South African organisation faces a "
                               f"challenge involving {topic}. Scenario details would appear here. "
                               f"{verb.capitalize()} the situation and recommend a course of action."),
                expected_answer=(f"Identification of the core issue, using {topic} to {verb} "
                                 f"the situation, and a justified recommendation tied to '{outcome}'."),
                marking_guidance=[
                    MarkingCriterion(criterion="Identification of the core issue", marks=3),
                    MarkingCriterion(criterion="Application of relevant frameworks", marks=6),
                    MarkingCriterion(criterion="Quality and justification of recommendation", marks=4),
                    MarkingCriterion(criterion="Structure and use of case evidence", marks=2),
                ],
                outcome_alignment=alignment,
            )

        # essay (default)
        return QuestionContent(
            question_type=QuestionType.ESSAY, bloom_level=bloom, marks=20,
            question_text=(f"{notice} {verb.capitalize()} the role of {topic} in achieving "
                           f"the outcome '{outcome}'. Support your argument with examples."),
            expected_answer=("An argued essay covering key theory, critical evaluation of "
                             "competing views, and supported examples."),
            marking_guidance=[
                MarkingCriterion(criterion="Coverage of relevant theory", marks=6),
                MarkingCriterion(criterion="Critical evaluation and argument", marks=8),
                MarkingCriterion(criterion="Use of relevant examples", marks=4),
                MarkingCriterion(criterion="Structure, coherence and referencing", marks=2),
            ],
            outcome_alignment=alignment,
        )