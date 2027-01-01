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


def _safe_pdf_text(text: str, unicode_font: bool = False) -> str:
    """Normalize text for PDF rendering.

    When a Unicode TrueType font is registered, preserve currency symbols (₹, €, £, $)
    and typographic punctuation natively. When falling back to core Helvetica fonts,
    map non-Latin-1 glyphs to clean ASCII equivalents so ReportLab never corrupts them.
    """
    text = text.replace("\u00a0", " ").replace("\t", "    ")
    if unicode_font:
        return text

    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u2026": "...",
        "\u2192": "->",
        "\u2265": ">=",
        "\u2264": "<=",
        "\u20b9": "INR ",
        "\u2713": "[OK]",
        "\u26a0": "[!]",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _register_pdf_fonts() -> tuple[str, str, bool]:
    """Register a clean Unicode TrueType font pair when available.

    Returns (regular_font_name, bold_font_name, is_unicode).
    Falls back safely to Helvetica / Helvetica-Bold if no TTFont is installed.
    """
    from pathlib import Path
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    regular_name = "ClearBriefSans"
    bold_name = "ClearBriefSans-Bold"

    registered = pdfmetrics.getRegisteredFontNames()
    if regular_name in registered and bold_name in registered:
        return regular_name, bold_name, True

    candidates = [
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\calibrib.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]

    for reg_path, bold_path in candidates:
        if Path(reg_path).is_file() and Path(bold_path).is_file():
            try:
                pdfmetrics.registerFont(TTFont(regular_name, reg_path))
                pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                pdfmetrics.registerFontFamily(
                    regular_name,
                    normal=regular_name,
                    bold=bold_name,
                )
                return regular_name, bold_name, True
            except Exception:
                continue

    return "Helvetica", "Helvetica-Bold", False


def _clean_spacing(text: str) -> str:
    """Ensure clean spacing without collapsing intentional content."""
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def generate_brief_pdf_bytes(
    brief_text: str,
    title: str = "ClearBrief Project Brief",
    engine_label: str = "",
) -> bytes:
    """Render the exact latest edited project brief text as a clean, formatted PDF.

    Guarantees:
    - Proper word, bullet, heading, and paragraph spacing (no negative word-space shrinkage).
    - Full Unicode currency symbol support (₹, €, £, $) when system TTFont is available.
    - Clean paragraph wrapping and automatic page breaks with no orphaned headings.
    - Closing note rendered intact inside a bordered callout box (never clipped/truncated).
    - Exact preservation of latest edited brief content and section order.
    """
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        HRFlowable,
        KeepTogether,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    regular_font, bold_font, is_unicode = _register_pdf_fonts()
    bullet_glyph = "\u2022" if is_unicode else "-"
    content_width = A4[0] - (36 * mm)

    buffer = io.BytesIO()

    def _draw_header_footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        width, height = A4

        # Header
        canvas.setFont(bold_font, 8)
        canvas.setFillColor(colors.HexColor("#4F46E5"))
        canvas.drawString(18 * mm, height - 11.5 * mm, "CLEARBRIEF  |  NEXGEN MINDS")
        canvas.setStrokeColor(colors.HexColor("#E2E8F0"))
        canvas.setLineWidth(0.5)
        canvas.line(18 * mm, height - 14.5 * mm, width - 18 * mm, height - 14.5 * mm)

        # Footer
        canvas.setStrokeColor(colors.HexColor("#E2E8F0"))
        canvas.setLineWidth(0.5)
        canvas.line(18 * mm, 15.5 * mm, width - 18 * mm, 15.5 * mm)
        canvas.setFont(regular_font, 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        footer_left = f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        if engine_label:
            footer_left += f"  |  {_safe_pdf_text(engine_label, is_unicode)}"
        canvas.drawString(18 * mm, 10.5 * mm, footer_left)
        canvas.drawRightString(width - 18 * mm, 10.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=_safe_pdf_text(title, is_unicode),
        author="ClearBrief - Team NEXGEN MINDS",
    )

    styles = getSampleStyleSheet()
    common_para = {
        "alignment": TA_LEFT,
        "wordWrap": "LTR",
        "splitLongWords": 1,
        "spaceShrinkage": 0.0,
    }

    title_style = ParagraphStyle(
        "CBTitle",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=15.5,
        leading=20,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=5,
        **common_para,
    )
    meta_style = ParagraphStyle(
        "CBMeta",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=8.5,
        leading=12.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=2,
        **common_para,
    )
    section_text_style = ParagraphStyle(
        "CBSectionText",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#4F46E5"),
        spaceBefore=0,
        spaceAfter=0,
        **common_para,
    )
    subheading_style = ParagraphStyle(
        "CBSubheading",
        parent=styles["Normal"],
        fontName=bold_font,
        fontSize=9.2,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=6,
        spaceAfter=3,
        keepWithNext=True,
        **common_para,
    )
    body_style = ParagraphStyle(
        "CBBody",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=9.2,
        leading=14,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=3.5,
        **common_para,
    )
    bullet_style = ParagraphStyle(
        "CBBullet",
        parent=body_style,
        leftIndent=15,
        firstLineIndent=0,
        bulletIndent=4,
        bulletFontName=bold_font,
        bulletFontSize=9.2,
        bulletColor=colors.HexColor("#4F46E5"),
        spaceAfter=3,
    )
    numbered_style = ParagraphStyle(
        "CBNumbered",
        parent=body_style,
        leftIndent=18,
        firstLineIndent=0,
        bulletIndent=2,
        bulletFontName=bold_font,
        bulletFontSize=8.8,
        bulletColor=colors.HexColor("#334155"),
        spaceAfter=4,
    )
    note_style = ParagraphStyle(
        "CBNote",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=8.6,
        leading=13,
        textColor=colors.HexColor("#334155"),
        spaceAfter=0,
        **common_para,
    )

    def _make_section_heading(text: str) -> Any:
        tbl = Table(
            [[Paragraph(escape(text), section_text_style)]],
            colWidths=[content_width],
            style=TableStyle(
                [
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 9),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ]
            ),
        )
        tbl.keepWithNext = True
        tbl.spaceAfter = 5
        return tbl

    def _make_note_callout(note_text: str) -> Any:
        tbl = Table(
            [[Paragraph(escape(note_text), note_style)]],
            colWidths=[content_width],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#4F46E5")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            ),
        )
        return KeepTogether([Spacer(1, 10), tbl])

    def _is_divider(line: str) -> bool:
        return bool(re.fullmatch(r"[=\-_*]{6,}", line))

    story: list[Any] = [
        Paragraph(escape(_clean_spacing(_safe_pdf_text(title, is_unicode))), title_style),
        HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#4F46E5"), spaceAfter=8),
    ]

    raw_lines = brief_text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    idx = 0
    total_lines = len(raw_lines)
    last_was_spacer = False

    while idx < total_lines:
        line = _clean_spacing(_safe_pdf_text(raw_lines[idx], is_unicode))
        idx += 1

        if not line:
            if not last_was_spacer and len(story) > 2:
                story.append(Spacer(1, 4.5))
                last_was_spacer = True
            continue

        if _is_divider(line):
            continue

        last_was_spacer = False

        # Closing disclaimer note: merge wrapped lines into one clean callout box so it never truncates or splits.
        if line.startswith("Note:"):
            note_parts = [line]
            while idx < total_lines:
                nxt = _clean_spacing(_safe_pdf_text(raw_lines[idx], is_unicode))
                if not nxt or _is_divider(nxt):
                    break
                note_parts.append(nxt)
                idx += 1
            story.append(_make_note_callout(" ".join(note_parts)))
            continue

        # Major numbered section headings or all-caps block headers
        if (
            re.match(r"^\d+\.\s+[A-Z0-9 &,/-]+$", line)
            or line in {"ORIGINAL CLIENT REQUEST", "EXPLICIT RESPONSIBILITIES STATED"}
        ):
            story.append(_make_section_heading(line))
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

        # Bullet items ("- item" or "• item") with clean native bulletText
        bullet_match = re.match(r"^(?:[-*\u2022])\s+(.+)$", line)
        if bullet_match:
            story.append(
                Paragraph(
                    escape(bullet_match.group(1).strip()),
                    bullet_style,
                    bulletText=bullet_glyph,
                )
            )
            continue

        # Numbered clarification questions ("1. (Category) Question...")
        num_match = re.match(r"^(\d+\.)\s+(.+)$", line)
        if num_match:
            story.append(
                Paragraph(
                    escape(num_match.group(2).strip()),
                    numbered_style,
                    bulletText=num_match.group(1),
                )
            )
            continue

        story.append(Paragraph(escape(line), body_style))

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return buffer.getvalue()
