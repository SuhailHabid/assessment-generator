"""LLM-backed provider using the Anthropic API.

Why Claude Sonnet (claude-sonnet-4-6) as the default:
- Question generation needs reliable instruction-following and good judgement
  (believable incorrect options, defensible marking rubrics). Sonnet is
  the quality/cost sweet spot at $3/$15 per million input/output tokens.
- Haiku (claude-haiku-4-5) at $1/$5 is a supported drop-in (GENERATION_MODEL
  env var) for cheap drafts; in testing its rubric quality is noticeably
  weaker, which matters more here than latency.
- Opus-class models are over-spec for this workload and ~1.7x the cost.
See docs/DEPLOYMENT_AND_COSTS.md for the monthly cost model.

Robustness: LLMs occasionally emit malformed JSON or fence it in markdown.
We strip fences, parse, validate through the same Pydantic models used by
the API, and retry once with the validation error fed back to the model.
"""
from __future__ import annotations

import json
import logging

import anthropic
from pydantic import TypeAdapter, ValidationError

from ..schemas import GenerationSpec, QuestionContent
from .base import GenerationError, GenerationProvider
from .prompts import build_generation_prompt, build_revision_prompt

logger = logging.getLogger(__name__)

_question_list = TypeAdapter(list[QuestionContent])


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


class AnthropicProvider(GenerationProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str):
        # timeout: fail loudly after 10 minutes rather than hanging the UI.
        self.client = anthropic.Anthropic(api_key=api_key, timeout=600.0,
                                          max_retries=1)
        self.model = model

    # -- internals ----------------------------------------------------------

    def _complete(self, prompt: str, max_tokens: int) -> str:
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APIStatusError as exc:
            raise GenerationError(f"Anthropic API error ({exc.status_code}): {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise GenerationError("Could not reach the Anthropic API. Check network/API key.") from exc
        return "".join(block.text for block in response.content if block.type == "text")

    def _parse_with_retry(self, prompt: str, raw: str, adapter, max_tokens: int):
        """Validate raw output; on failure, ask the model to fix it once."""
        try:
            return adapter.validate_python(json.loads(_strip_fences(raw)))
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.warning("First parse failed (%s); retrying once", type(exc).__name__)
            retry_prompt = (f"{prompt}\n\nYour previous response was invalid:\n{raw[:2000]}\n\n"
                            f"Validation error:\n{exc}\n\nReturn corrected JSON only.")
            raw2 = self._complete(retry_prompt, max_tokens)
            try:
                return adapter.validate_python(json.loads(_strip_fences(raw2)))
            except (json.JSONDecodeError, ValidationError) as exc2:
                raise GenerationError(
                    "The model returned invalid question JSON twice; please try again.") from exc2

    # -- interface ----------------------------------------------------------

    def generate(self, spec: GenerationSpec) -> list[QuestionContent]:
        prompt = build_generation_prompt(spec)
        # 800 tokens per question + 1000 fixed overhead, capped at 24000.
        max_tokens = min(800 * spec.num_questions + 1000, 24000)
        raw = self._complete(prompt, max_tokens)
        questions = self._parse_with_retry(prompt, raw, _question_list, max_tokens)
        if not questions:
            raise GenerationError("The model returned an empty question list.")
        return questions[: spec.num_questions]

    def revise(self, spec: GenerationSpec, question: QuestionContent,
               feedback: str) -> QuestionContent:
        prompt = build_revision_prompt(spec, question, feedback)
        raw = self._complete(prompt, 2000)
        return self._parse_with_retry(prompt, raw, TypeAdapter(QuestionContent), 2000)
