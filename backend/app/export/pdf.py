"""PDF export: a printable exam paper followed by a marking memorandum.

reportlab (pure Python) was chosen over weasyprint/wkhtmltopdf because it
needs no system-level dependencies, which keeps the Docker image slim and
the local setup to a single pip install.
"""
from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (HRFlowable, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from ..schemas import (QUALIFICATION_LABELS, QUESTION_TYPE_LABELS,
                       AssessmentOut, QuestionContent)

INK = colors.HexColor("#21242c")
SOFT = colors.HexColor("#5a5e6b")
STAMP = colors.HexColor("#8c2f39")
RULE = colors.HexColor("#c9c7bd")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Times-Bold",
                                fontSize=20, leading=24, textColor=INK, spaceAfter=4),
        "meta": ParagraphStyle("m", parent=base["Normal"], fontSize=9.5,
                               leading=14, textColor=SOFT),
        "section": ParagraphStyle("s", parent=base["Heading1"], fontName="Times-Bold",
                                  fontSize=15, textColor=INK, spaceBefore=10, spaceAfter=8),
        "qhead": ParagraphStyle("q", parent=base["Heading2"], fontName="Times-Bold",
                                fontSize=12, textColor=INK, spaceBefore=10, spaceAfter=3),
        "marks": ParagraphStyle("k", parent=base["Normal"], fontName="Courier-Bold",
                                fontSize=10, textColor=STAMP, alignment=TA_RIGHT),
        "body": ParagraphStyle("b", parent=base["Normal"], fontSize=10.5,
                               leading=15, textColor=INK, spaceAfter=4),
        "option": ParagraphStyle("o", parent=base["Normal"], fontSize=10.5,
                                 leading=15, textColor=INK, leftIndent=14, spaceAfter=2),
        "small": ParagraphStyle("x", parent=base["Normal"], fontSize=8.5,
                                leading=12, textColor=SOFT),
    }


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\n", "<br/>"))


def _question_header(n: int, content: QuestionContent, s: dict, memo: bool = False):
    """Question heading with the mark allocation right-aligned, exam-paper style."""
    label = f"Question {n}" + ("" if memo else f"  ({QUESTION_TYPE_LABELS[content.question_type]})")
    return Table(
        [[Paragraph(label, s["qhead"]), Paragraph(f"[{content.marks}]", s["marks"])]],
        colWidths=[140 * mm, 30 * mm],
        style=TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]),
    )


def assessment_to_pdf(assessment: AssessmentOut, include_memo: bool = True) -> bytes:
    """Build the PDF.

    include_memo=True  -> marker copy: question paper + marking memorandum.
    include_memo=False -> student copy: question paper only.
    """
    s = _styles()
    spec = assessment.spec
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=assessment.title, author="Assessment Generator",
    )

    story = [
        Paragraph(_escape(assessment.title), s["title"]),
        Paragraph(
            f"<b>Topic:</b> {_escape(spec.topic)}<br/>"
            f"<b>Qualification level:</b> {QUALIFICATION_LABELS[spec.qualification_level]}<br/>"
            f"<b>Learning outcome:</b> {_escape(spec.learning_outcome)}<br/>"
            f"<b>Difficulty:</b> {spec.difficulty.value} &nbsp;&nbsp; "
            f"<b>Total marks:</b> {assessment.total_marks}<br/>"
            f"<b>Generated:</b> {assessment.created_at:%Y-%m-%d %H:%M} UTC "
            f"({assessment.provider}{f' / {assessment.model}' if assessment.model else ''})",
            s["meta"]),
        Spacer(1, 6),
        HRFlowable(width="100%", thickness=1, color=INK),
        Paragraph("Question paper", s["section"]),
    ]

    # ---- Question paper -----------------------------------------------------
    for q in assessment.questions:
        content = q.content
        story.append(_question_header(q.position, content, s))
        story.append(Spacer(1, 3))
        story.append(Paragraph(_escape(content.question_text), s["body"]))
        if content.options:
            for option in content.options:
                story.append(Paragraph(
                    f"<b>{option.label}.</b> {_escape(option.text)}", s["option"]))

    # ---- Marking memorandum (marker copy only, on its own page) -------------
    if not include_memo:
        doc.build(story)
        return buffer.getvalue()

    story += [
        PageBreak(),
        Paragraph("Marking memorandum", s["section"]),
        Paragraph("For markers and moderators only. Not for distribution to students.",
                  s["small"]),
        Spacer(1, 4),
    ]
    for q in assessment.questions:
        content = q.content
        story.append(_question_header(q.position, content, s, memo=True))
        story.append(Spacer(1, 3))
        story.append(Paragraph(
            f"<b>Expected answer:</b> {_escape(content.expected_answer)}", s["body"]))
        if content.marking_guidance:
            rows = [[Paragraph(_escape(c.criterion), s["body"]),
                     Paragraph(f"[{c.marks}]", s["marks"])]
                    for c in content.marking_guidance]
            story.append(Table(
                rows, colWidths=[150 * mm, 20 * mm],
                style=TableStyle([
                    ("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (0, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ])))
        story.append(Paragraph(
            f"<i>Outcome alignment:</i> {_escape(content.outcome_alignment)} "
            f"&nbsp;·&nbsp; <i>Bloom level:</i> {content.bloom_level}", s["small"]))

    doc.build(story)
    return buffer.getvalue()
