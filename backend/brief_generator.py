"""Structured and editable project brief generator for ClearBrief.

Builds structured project brief sections, an editable plain-text brief, and
clean downloadable PDF exports grounded strictly in the latest brief text.
Explicitly marks absent details as unconfirmed instead of inventing scope.
"""

from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape

NOT_SPECIFIED = "Not specified in client request — requires confirmation."


def _format_bullets(items: list[str], empty_text: str = NOT_SPECIFIED) -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- {item}" for item in items)


def _group_questions_by_priority(questions: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {"High": [], "Medium": [], "Low": []}
    for q in questions:
        priority = q.get("priority", "Medium")
        if priority not in grouped:
            priority = "Medium"
        grouped[priority].append(q)
    return grouped


def build_structured_brief(
    original_request: str,
    analysis: dict[str, Any],
) -> dict[str, Any]:
    """Build structured brief sections and an editable plain-text brief."""
    req = analysis.get("requirements", {})
    vague_phrases = analysis.get("vague_phrases", [])
    missing_items = analysis.get("missing_information", [])
    questions = analysis.get("clarification_questions", [])
    metrics = analysis.get("metrics", {})
    engine_label = (
        "AI-Assisted Analysis"
        if analysis.get("engine_mode") == "ai_assisted"
        else "Rule-Based Analysis"
    )
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Project Overview (strictly factual, no invented goals)
    overview_parts = [
        analysis.get("summary") or "Project scope derived from the submitted client request.",
        f"Clarity Score: {metrics.get('clarity_score', 0)}/100 ({metrics.get('risk_label', 'Needs Review')}).",
    ]
    overview_text = " ".join(overview_parts)

    confirmed = list(req.get("confirmed_requirements", []))
    features = list(req.get("requested_features", []))
    deliverables = list(req.get("deliverables", []))
    pages = list(req.get("pages", []))
    constraints = list(req.get("constraints", []))
    timeline = list(req.get("deadlines", []))
    responsibilities = list(req.get("responsibilities", []))

    budget_lines = [c for c in constraints if c.lower().startswith("budget")]
    other_constraints = [c for c in constraints if not c.lower().startswith("budget")]

    missing_lines = [
        f"[{item['status']}] {item['category']}: {item['reason']}"
        for item in missing_items
    ]

    vague_lines = [
        f'"{vague["phrase"]}" ({vague["category"]}): {vague["explanation"]}'
        for vague in vague_phrases
    ]

    to_confirm_lines: list[str] = list(vague_lines)
    if not responsibilities:
        to_confirm_lines.append(
            "Ownership & responsibilities: Confirm who handles content, hosting, domain, approvals, and maintenance."
        )
    if not timeline:
        to_confirm_lines.append(
            "Target timeline: Confirm milestone dates and final launch deadline."
        )

    grouped_q = _group_questions_by_priority(questions)

    # Budget & Timeline combined summary for clarity in exports
    budget_and_timeline: list[str] = []
    if budget_lines:
        budget_and_timeline.extend(budget_lines)
    else:
        budget_and_timeline.append("Budget: Not specified in client request — requires confirmation.")
    if timeline:
        budget_and_timeline.extend([f"Timeline: {t}" for t in timeline])
    else:
        budget_and_timeline.append("Timeline: Not specified in client request — requires confirmation.")

    lines: list[str] = [
        "============================================================",
        "CLEARBRIEF — PROJECT BRIEF",
        "Prepared by ClearBrief (Team NEXGEN MINDS)",
        f"Generated: {generated_at} | Mode: {engine_label}",
        f"Clarity Score: {metrics.get('clarity_score', 0)}/100 — {metrics.get('risk_label', '')}",
        "============================================================",
        "",
        "ORIGINAL CLIENT REQUEST",
        "------------------------------------------------------------",
        original_request.strip(),
        "",
        "1. PROJECT OVERVIEW",
        "------------------------------------------------------------",
        overview_text,
        "",
        "2. CONFIRMED REQUIREMENTS",
        "------------------------------------------------------------",
        "Explicitly Stated Requirements:",
        _format_bullets(confirmed),
        "",
        "Requested Features:",
        _format_bullets(features, "No specific features explicitly listed — requires confirmation."),
        "",
        "3. DELIVERABLES",
        "------------------------------------------------------------",
        _format_bullets(deliverables),
        "",
        "Website Pages:",
        _format_bullets(pages, "No specific website pages explicitly named — requires confirmation."),
        "",
        "4. CONSTRAINTS, BUDGET & TIMELINE",
        "------------------------------------------------------------",
        "Budget & Timeline:",
        _format_bullets(budget_and_timeline),
        "",
        "Technical & Other Constraints:",
        _format_bullets(
            other_constraints,
            "No explicit tech, performance, or compliance constraints stated — requires confirmation.",
        ),
        "",
        "5. RESPONSIBILITIES",
        "------------------------------------------------------------",
        _format_bullets(
            responsibilities,
            "No explicit ownership or responsibilities assigned — requires confirmation.",
        ),
        "",
        "6. MISSING INFORMATION",
        "------------------------------------------------------------",
        _format_bullets(
            missing_lines,
            "All 9 tracked project dimensions appear to be addressed in the request.",
        ),
        "",
        "7. VAGUE PHRASES & ITEMS TO BE CONFIRMED",
        "------------------------------------------------------------",
        _format_bullets(
            to_confirm_lines,
            "No ambiguous phrases detected — still verify acceptance criteria before kickoff.",
        ),
        "",
        "8. CLARIFICATION QUESTIONS",
        "------------------------------------------------------------",
    ]

    for level in ("High", "Medium", "Low"):
        level_questions = grouped_q[level]
        lines.append(f"[{level.upper()} PRIORITY]")
        if level_questions:
            for idx, q in enumerate(level_questions, start=1):
                lines.append(f"{idx}. ({q['category']}) {q['question']}")
        else:
            lines.append("- None")
        lines.append("")

    lines.extend(
        [
            "============================================================",
            "Note: This brief contains only explicitly stated information.",
            "Unconfirmed or missing details must be approved by the client",
            "before finalizing scope, cost, or delivery dates.",
            "============================================================",
        ]
    )

    editable_text = "\n".join(lines)

    return {
        "generated_at": generated_at,
        "engine_label": engine_label,
        "sections": {
            "project_overview": overview_text,
            "confirmed_requirements": confirmed,
            "requested_features": features,
            "deliverables": deliverables,
            "pages": pages,
            "constraints": constraints,
            "budget": budget_lines,
            "timeline": timeline,
            "responsibilities": responsibilities,
            "missing_information": missing_items,
            "vague_phrases": vague_phrases,
            "items_to_be_confirmed": to_confirm_lines,
            "clarification_questions": grouped_q,
        },
        "editable_text": editable_text,
    }


def _safe_pdf_text(text: str) -> str:
    """Replace unsupported Unicode punctuation with clean ASCII equivalents for core PDF fonts."""
    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2026": "...",
        "\u2192": "->",
        "\u2265": ">=",
        "\u2264": "<=",
        "\u20b9": "INR ",
        "\u00a0": " ",
        "\u2713": "[OK]",
        "\u26a0": "[!]",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    # Strip any remaining non-latin-1 characters gracefully so ReportLab never crashes.
    return text.encode("latin-1", errors="replace").decode("latin-1")


def generate_brief_pdf_bytes(
    brief_text: str,
    title: str = "ClearBrief Project Brief",
    engine_label: str = "",
) -> bytes:
    """Render the exact latest edited project brief text as a clean, formatted PDF."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    buffer = io.BytesIO()

    def _draw_header_footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        width, height = A4
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(colors.HexColor("#4F46E5"))
        canvas.drawString(18 * mm, height - 11 * mm, "CLEARBRIEF  |  NEXGEN MINDS")

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        footer_left = f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        if engine_label:
            footer_left += f"  |  {_safe_pdf_text(engine_label)}"
        canvas.drawString(18 * mm, 10 * mm, footer_left)
        canvas.drawRightString(width - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=_safe_pdf_text(title),
        author="ClearBrief - Team NEXGEN MINDS",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CBTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "CBMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#475569"),
        spaceAfter=2,
    )
    section_style = ParagraphStyle(
        "CBSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=colors.HexColor("#4F46E5"),
        spaceBefore=10,
        spaceAfter=3,
    )
    subheading_style = ParagraphStyle(
        "CBSubheading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.2,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=5,
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "CBBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.2,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=2,
    )
    bullet_style = ParagraphStyle(
        "CBBullet",
        parent=body_style,
        leftIndent=12,
        firstLineIndent=-7,
        spaceAfter=2,
    )

    story: list[Any] = [
        Paragraph(escape(_safe_pdf_text(title)), title_style),
        HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#4F46E5"), spaceAfter=8),
    ]

    for raw_line in brief_text.splitlines():
        line = _safe_pdf_text(raw_line).strip()
        if not line:
            story.append(Spacer(1, 3))
            continue

        # Skip pure ASCII divider bars like ==== or ----
        if re.fullmatch(r"[=\-_*]{6,}", line):
            continue

        # Major numbered headings or all-caps block headers
        if (
            re.match(r"^\d+\.\s+[A-Z0-9 &,/-]+$", line)
            or line in {"ORIGINAL CLIENT REQUEST", "EXPLICIT RESPONSIBILITIES STATED"}
        ):
            story.append(Paragraph(escape(line), section_style))
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceAfter=3))
            continue

        # Banner metadata lines
        if (
            line.startswith("CLEARBRIEF")
            or line.startswith("Prepared by ")
            or line.startswith("Generated: ")
            or line.startswith("Clarity Score: ")
        ):
            story.append(Paragraph(escape(line), meta_style))
            continue

        # Priority group labels or sub-labels ending with ":"
        if re.match(r"^\[[A-Z ]+PRIORITY\]$", line) or (
            line.endswith(":") and len(line) <= 60 and not line.startswith("-")
        ):
            story.append(Paragraph(escape(line), subheading_style))
            continue

        # Bullet items and numbered clarification questions
        if line.startswith("- "):
            story.append(Paragraph(f"&bull;&nbsp;{escape(line[2:].strip())}", bullet_style))
            continue

        if re.match(r"^\d+\.\s+", line):
            story.append(Paragraph(escape(line), bullet_style))
            continue

        story.append(Paragraph(escape(line), body_style))

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return buffer.getvalue()
