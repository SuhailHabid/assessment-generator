"""Rule-based quality checks run on every question after generation.

Prompts steer the model but don't guarantee good output. These checks are
the safety net — deterministic rules that flag problems for the reviewer.
The checker never rewrites content; a human resolves every flag.

Covers: clarity, difficulty (Bloom level vs NQF band), outcome alignment,
and answer validity (model answer present, rubric sums, no duplicate options).
"""
from __future__ import annotations

import re

from ..schemas import (BLOOM_BY_LEVEL, GenerationSpec, QualityFlag,
                       QualityReport, QuestionContent, QuestionType)

# Common instruction verbs that appear in learning outcomes but carry no
# content meaning — stripping them means the alignment check compares
# subject-matter words only (e.g. "photosynthesis", not "explain").
_OUTCOME_VERBS = {
    "explain", "describe", "discuss", "analyse", "analyze", "evaluate",
    "identify", "define", "compare", "apply", "demonstrate", "assess",
    "examine", "outline", "justify", "illustrate", "critically",
    "show", "understand", "understanding", "knowledge", "recognise",
    "recognize", "summarise", "summarize", "list", "state",
}

_BANNED_PATTERNS = [
    (r"\ball of the above\b", "Avoid 'all of the above' options"),
    (r"\bnone of the above\b", "Avoid 'none of the above' options"),
    (r"\bnot\b[^.?]*\bnot\b", "Possible double negative in the question"),
]

# Phrases that indicate the LLM left draft reasoning or mid-sentence
# self-correction inside content that should be final marker-facing text.
_DRAFT_PATTERNS = [
    r"\bwait\b",
    r"\brecalculat",
    r"\blet me\b",
    r"\bactually,",
    r"\bhmm\b",
    r"\bon second thought\b",
    r"\bcorrection:",
]

# Mark bands per question type (min, max), matching prompt rule 6.
_MARK_BANDS = {
    QuestionType.MULTIPLE_CHOICE: (1, 2),
    QuestionType.TRUE_FALSE: (1, 2),
    QuestionType.SHORT_ANSWER: (3, 6),
    QuestionType.ESSAY: (10, 25),
    QuestionType.CASE_STUDY: (10, 25),
}


def _keywords(text: str) -> set[str]:
    stop = {"the", "and", "of", "to", "a", "in", "for", "on", "with", "an", "be",
            "is", "are", "their", "how", "this", "that", "by", "or", "as", "at"}
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in stop}


def evaluate_question(content: QuestionContent, spec: GenerationSpec) -> QualityReport:
    flags: list[QualityFlag] = []

    def add_flag(severity: str, code: str, message: str) -> None:
        flags.append(QualityFlag(severity=severity, code=code, message=message))

    text = content.question_text

    # --- Clarity -----------------------------------------------------------
    if len(text) < 30:
        add_flag("warning", "question_too_short", "Question text is very short; it may lack context.")
    if len(text) > 2500 and content.question_type != QuestionType.CASE_STUDY:
        add_flag("warning", "question_too_long", "Question text is unusually long for this question type.")
    for pattern, message in _BANNED_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            add_flag("warning", "clarity", message)

    # --- Difficulty / level alignment ---------------------------------------
    allowed = BLOOM_BY_LEVEL[spec.qualification_level]
    if content.bloom_level not in allowed:
        add_flag("warning", "bloom_mismatch",
             f"Bloom level '{content.bloom_level}' falls outside the band "
             f"({', '.join(allowed)}) expected at {spec.qualification_level.value.upper()}.")
    lo, hi = _MARK_BANDS[content.question_type]
    if not (lo <= content.marks <= hi):
        add_flag("warning", "marks_vs_demand",
             f"{content.marks} marks looks out of range ({lo}-{hi}) for a "
             f"{content.question_type.value} question.")

    # --- Outcome alignment ---------------------------------------------------
    # outcome_alignment is excluded — it is model-generated justification and
    # will always contain the right vocabulary, defeating the check. Only the
    # question text is tested. When outcome_kw is empty (the outcome is
    # entirely instruction-level words like "show understanding of <topic>"),
    # no meaningful keyword check is possible and the check is skipped.
    topic_kw = _keywords(spec.topic)
    outcome_kw = _keywords(spec.learning_outcome) - _OUTCOME_VERBS - topic_kw
    question_kw = _keywords(text)
    if outcome_kw and not (outcome_kw & question_kw):
        add_flag("error", "alignment",
             "Question does not appear to assess the stated learning outcome — "
             "check the question tests what the outcome requires.")

    # --- Answer validity ------------------------------------------------------
    if not content.expected_answer.strip():
        add_flag("error", "no_answer", "Expected answer / model answer is missing.")
    for pattern in _DRAFT_PATTERNS:
        if re.search(pattern, content.expected_answer, flags=re.IGNORECASE) or \
                re.search(pattern, text, flags=re.IGNORECASE):
            add_flag("error", "draft_language",
                 "Content contains draft reasoning or self-correction (e.g. 'wait, "
                 "recalculating') — revise so only the final answer remains.")
            break
    # Rubric totals are enforced as a hard rule in the QuestionContent schema,
    # so a mismatched rubric can never reach this point.
    if not content.marking_guidance and content.marks > 2:
        add_flag("warning", "no_rubric",
             "No marking guidance for a question worth more than 2 marks.")

    if content.options:
        # Choice questions: selecting the option is the only markable action.
        asks_justification = re.search(r"\bjustif|\bexplain\b|\bgive .{0,20}reason",
                                       text, flags=re.IGNORECASE)
        if len(content.marking_guidance) > 1 and not asks_justification:
            add_flag("error", "rubric_unrequested",
                 "Rubric awards marks for justification/explanation the question never asks "
                 "for — a student answering the question as written cannot earn full marks.")

        texts = [o.text.strip().lower() for o in content.options]
        if len(set(texts)) != len(texts):
            add_flag("error", "duplicate_options", "Two or more options have identical text.")
        if content.question_type == QuestionType.MULTIPLE_CHOICE:
            lengths = [len(o.text) for o in content.options]
            correct = next(o for o in content.options if o.is_correct)
            if len(correct.text) > 1.8 * (sum(lengths) / len(lengths)):  # 80% longer than average
                add_flag("warning", "key_length",
                     "The correct option is much longer than the incorrect "
                     "options — a common giveaway.")

    # --- Score ---------------------------------------------------------------
    score = 100
    for f in flags:
        score -= 30 if f.severity == "error" else 10
    if any(f.code == "alignment" for f in flags):
        score = min(score, 40)
    return QualityReport(score=max(score, 0), flags=flags)


def flag_duplicates(contents: list[QuestionContent],
                    spec: GenerationSpec) -> dict[int, QualityFlag]:
    """Flag questions whose text heavily overlaps an earlier one on the same paper.

    Topic and outcome words are excluded before comparing — every question
    shares those legitimately. The later question of a near-duplicate pair
    gets the flag, keyed by its list index.
    """
    flags: dict[int, QualityFlag] = {}
    shared_vocabulary = _keywords(spec.topic) | _keywords(spec.learning_outcome)
    keyword_sets = [_keywords(c.question_text) - shared_vocabulary for c in contents]
    for j in range(1, len(contents)):
        for i in range(j):
            a, b = keyword_sets[i], keyword_sets[j]
            if len(a) < 3 or len(b) < 3:
                continue  # too few distinctive words to judge similarity
            overlap = len(a & b) / min(len(a), len(b))
            if overlap >= 0.7 and j not in flags:
                flags[j] = QualityFlag(
                    severity="warning", code="possible_duplicate",
                    message=f"Question text overlaps heavily with question {i + 1} — "
                            f"check these are not testing the same concept.")
    return flags


def drop_exact_duplicates(contents: list[QuestionContent]) -> list[QuestionContent]:
    """Remove exact duplicate questions (case and whitespace insensitive).
    Near-duplicates are flagged by flag_duplicates instead.
    """
    seen: set[str] = set()
    unique: list[QuestionContent] = []
    for content in contents:
        key = " ".join(content.question_text.lower().split())
        if key not in seen:
            seen.add(key)
            unique.append(content)
    return unique
