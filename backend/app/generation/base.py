"""Provider interface for question generation.

Generation logic is isolated behind this interface so the application
layer never knows (or cares) whether questions came from an LLM, a
rule-based template, or anything else. This is the "clear separation
between generation logic, application logic, and user/API interface"
the brief asks for.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..schemas import GenerationSpec, QuestionContent


class GenerationError(Exception):
    """Raised when a provider cannot produce valid structured output."""


class GenerationProvider(ABC):
    name: str = "base"
    model: str | None = None

    @abstractmethod
    def generate(self, spec: GenerationSpec) -> list[QuestionContent]:
        """Produce `spec.num_questions` structured questions."""

    @abstractmethod
    def revise(self, spec: GenerationSpec, question: QuestionContent,
               feedback: str) -> QuestionContent:
        """Regenerate one question taking reviewer feedback into account."""
