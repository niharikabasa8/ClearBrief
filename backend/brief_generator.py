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

    Uses ReportLab's simpleSplit() with explicit trailing word spaces on wrapped
    lines inside custom Flowables so that BOTH visual rendering AND copy-paste /
    text extraction preserve spaces between every word and never merge bullets
    with adjacent paragraphs.

    Guarantees:
    - Proper word, bullet, heading, and paragraph spacing (zero negative Tw).
    - Full Unicode currency symbol support (₹, €, £, $) when system TTFont is available.
    - Clean paragraph wrapping and automatic page breaks with no orphaned headings.
    - Closing note rendered intact inside a bordered callout box (never clipped/truncated).
    - Exact preservation of latest edited brief content and section order.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.utils import simpleSplit
    from reportlab.platypus import Flowable, KeepTogether, SimpleDocTemplate, Spacer

    regular_font, bold_font, is_unicode = _register_pdf_fonts()
    bullet_glyph = "\u2022" if is_unicode else "-"
    content_width = A4[0] - (36 * mm)

    class _WrappedBlock(Flowable):
        """Draws wrapped left-aligned text lines with exact spacing and optional hanging bullet."""

        def __init__(
            self,
            text: str,
            font_name: str,
            font_size: float,
            leading: float,
            color: Any,
            width: float,
            left_indent: float = 0.0,
            space_before: float = 0.0,
            space_after: float = 3.5,
            prefix: str | None = None,
            prefix_font: str | None = None,
            prefix_size: float | None = None,
            prefix_color: Any = None,
            prefix_x: float = 0.0,
            underline_color: Any = None,
            underline_thickness: float = 0.0,
            underline_gap: float = 3.0,
            keep_with_next: bool = False,
            append_trailing_space_on_last: bool = False,
        ) -> None:
            super().__init__()
            self.text = text
            self.font_name = font_name
            self.font_size = font_size
            self.leading = leading
            self.color = color
            self.block_width = width
            self.left_indent = left_indent
            self.spaceBefore = space_before
            self.spaceAfter = space_after
            self.prefix = prefix
            self.prefix_font = prefix_font or font_name
            self.prefix_size = prefix_size or font_size
            self.prefix_color = prefix_color or color
            self.prefix_x = prefix_x
            self.underline_color = underline_color
            self.underline_thickness = underline_thickness
            self.underline_gap = underline_gap
            self.keepWithNext = keep_with_next
            self.append_trailing_space_on_last = append_trailing_space_on_last

            text_width = max(40.0, self.block_width - self.left_indent)
            self._lines = simpleSplit(self.text, self.font_name, self.font_size, text_width) or [""]

        def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
            self.block_width = availWidth
            text_width = max(40.0, availWidth - self.left_indent)
            self._lines = simpleSplit(self.text, self.font_name, self.font_size, text_width) or [""]
            height = len(self._lines) * self.leading
            if self.underline_color is not None and self.underline_thickness > 0:
                height += self.underline_gap + self.underline_thickness
            return availWidth, height

        def split(self, availWidth: float, availHeight: float) -> list[Flowable]:
            # Never split short items, headings, or prefix lines awkwardly.
            if self.keepWithNext or len(self._lines) <= 2 or self.prefix is not None:
                return []
            self.wrap(availWidth, availHeight)
            fit_lines = int(availHeight // self.leading)
            if fit_lines < 2 or fit_lines >= len(self._lines):
                return []
            first_text = " ".join(self._lines[:fit_lines])
            rest_text = " ".join(self._lines[fit_lines:])
            head = _WrappedBlock(
                first_text,
                self.font_name,
                self.font_size,
                self.leading,
                self.color,
                availWidth,
                left_indent=self.left_indent,
                space_before=self.spaceBefore,
                space_after=0.0,
                append_trailing_space_on_last=True,
            )
            tail = _WrappedBlock(
                rest_text,
                self.font_name,
                self.font_size,
                self.leading,
                self.color,
                availWidth,
                left_indent=self.left_indent,
                space_before=0.0,
                space_after=self.spaceAfter,
                append_trailing_space_on_last=self.append_trailing_space_on_last,
            )
            return [head, tail]

        def draw(self) -> None:
            c = self.canv
            c.saveState()
            total_height = len(self._lines) * self.leading
            if self.underline_color is not None and self.underline_thickness > 0:
                total_height += self.underline_gap + self.underline_thickness
            top_baseline = total_height - self.font_size

            # Draw optional bullet / question number at its own hanging x-position
            if self.prefix is not None:
                c.setFont(self.prefix_font, self.prefix_size)
                c.setFillColor(self.prefix_color)
                c.drawString(self.prefix_x, top_baseline, self.prefix + " ")

            # Draw wrapped text lines with an explicit trailing space before T*
            # so PDF text extractors and copy-paste never join words across wrapped lines.
            tx = c.beginText(self.left_indent, top_baseline)
            tx.setFont(self.font_name, self.font_size)
            tx.setLeading(self.leading)
            tx.setWordSpace(0.0)
            tx.setCharSpace(0.0)
            c.setFillColor(self.color)
            last_idx = len(self._lines) - 1
            for i, ln in enumerate(self._lines):
                needs_space = (i < last_idx) or self.append_trailing_space_on_last
                draw_ln = ln + " " if (needs_space and not ln.endswith(" ")) else ln
                tx.textLine(draw_ln)
            c.drawText(tx)

            if self.underline_color is not None and self.underline_thickness > 0:
                c.setStrokeColor(self.underline_color)
                c.setLineWidth(self.underline_thickness)
                c.line(0, 0, self.block_width, 0)
            c.restoreState()

    class _NoteCalloutBox(Flowable):
        """Bordered callout box that measures exact wrapped note height so it never truncates."""

        def __init__(self, text: str, width: float) -> None:
            super().__init__()
            self.text = text
            self.box_width = width
            self.font_name = regular_font
            self.font_size = 8.6
            self.leading = 13.0
            self.pad_left = 12.0
            self.pad_right = 12.0
            self.pad_top = 9.0
            self.pad_bottom = 9.0
            self.spaceBefore = 10.0
            self.spaceAfter = 4.0
            self._lines: list[str] = []

        def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
            self.box_width = availWidth
            inner_width = max(60.0, availWidth - self.pad_left - self.pad_right)
            self._lines = simpleSplit(self.text, self.font_name, self.font_size, inner_width) or [""]
            box_height = self.pad_top + self.pad_bottom + (len(self._lines) * self.leading)
            return availWidth, box_height

        def draw(self) -> None:
            c = self.canv
            c.saveState()
            box_height = self.pad_top + self.pad_bottom + (len(self._lines) * self.leading)

            # Background fill & border
            c.setFillColor(colors.HexColor("#F8FAFC"))
            c.setStrokeColor(colors.HexColor("#CBD5E1"))
            c.setLineWidth(0.6)
            c.rect(0, 0, self.box_width, box_height, fill=1, stroke=1)

            # Indigo left accent bar
            c.setFillColor(colors.HexColor("#4F46E5"))
            c.rect(0, 0, 3.0, box_height, fill=1, stroke=0)

            # Wrapped note text with guaranteed trailing space before T*
            top_baseline = box_height - self.pad_top - self.font_size
            tx = c.beginText(self.pad_left, top_baseline)
            tx.setFont(self.font_name, self.font_size)
            tx.setLeading(self.leading)
            tx.setWordSpace(0.0)
            tx.setCharSpace(0.0)
            c.setFillColor(colors.HexColor("#334155"))
            last_idx = len(self._lines) - 1
            for i, ln in enumerate(self._lines):
                draw_ln = ln + " " if (i < last_idx and not ln.endswith(" ")) else ln
                tx.textLine(draw_ln)
            c.drawText(tx)
            c.restoreState()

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
        bottomMargin=24 * mm,
        title=_safe_pdf_text(title, is_unicode),
        author="ClearBrief - Team NEXGEN MINDS",
    )

    color_title = colors.HexColor("#0F172A")
    color_brand = colors.HexColor("#4F46E5")
    color_meta = colors.HexColor("#475569")
    color_body = colors.HexColor("#1E293B")
    color_sub = colors.HexColor("#334155")
    color_rule = colors.HexColor("#CBD5E1")

    def _is_divider(line: str) -> bool:
        return bool(re.fullmatch(r"[=\-_*]{6,}", line))

    story: list[Any] = [
        _WrappedBlock(
            _clean_spacing(_safe_pdf_text(title, is_unicode)),
            bold_font,
            15.5,
            20.0,
            color_title,
            content_width,
            space_after=8.0,
            underline_color=color_brand,
            underline_thickness=1.5,
            underline_gap=4.0,
            keep_with_next=True,
        ),
    ]

    raw_lines = brief_text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    idx = 0
    total_lines = len(raw_lines)
    last_was_spacer = False

    while idx < total_lines:
        raw_line = raw_lines[idx]
        idx += 1

        # Split any inline bullet placed after prose BEFORE _safe_pdf_text maps '•' -> '-'
        # so bullets always start cleanly on their own line in BOTH Unicode and fallback fonts.
        if "\u2022" in raw_line and re.search(r"\S\s*\u2022\s+\S", raw_line):
            parts = [p.strip() for p in re.split(r"\s*\u2022\s+", raw_line) if p.strip()]
            if len(parts) > 1:
                rebuilt = [parts[0]] + [f"- {p}" for p in parts[1:]]
                raw_lines[idx:idx] = rebuilt
                total_lines = len(raw_lines)
                continue

        line = _clean_spacing(_safe_pdf_text(raw_line, is_unicode))

        if not line:
            if not last_was_spacer and len(story) > 1:
                story.append(Spacer(1, 5.0))
                last_was_spacer = True
            continue

        if _is_divider(line):
            continue

        last_was_spacer = False

        # Closing disclaimer note: merge wrapped lines into one exact-height callout box.
        if line.startswith("Note:"):
            note_parts = [line]
            while idx < total_lines:
                nxt = _clean_spacing(_safe_pdf_text(raw_lines[idx], is_unicode))
                if not nxt or _is_divider(nxt):
                    break
                note_parts.append(nxt)
                idx += 1
            story.append(KeepTogether([Spacer(1, 8.0), _NoteCalloutBox(" ".join(note_parts), content_width)]))
            continue

        # Major numbered section headings or all-caps block headers
        if (
            re.match(r"^\d+\.\s+[A-Z0-9 &,/-]+$", line)
            or line in {"ORIGINAL CLIENT REQUEST", "EXPLICIT RESPONSIBILITIES STATED"}
        ):
            story.append(
                _WrappedBlock(
                    line,
                    bold_font,
                    10.5,
                    14.5,
                    color_brand,
                    content_width,
                    space_before=10.0,
                    space_after=5.0,
                    underline_color=color_rule,
                    underline_thickness=0.75,
                    underline_gap=3.0,
                    keep_with_next=True,
                )
            )
            continue

        # Banner metadata lines
        if (
            line.startswith("CLEARBRIEF")
            or line.startswith("Prepared by ")
            or line.startswith("Generated: ")
            or line.startswith("Clarity Score: ")
        ):
            story.append(
                _WrappedBlock(
                    line,
                    regular_font,
                    8.5,
                    12.5,
                    color_meta,
                    content_width,
                    space_after=2.0,
                )
            )
            continue

        # Priority group labels or sub-labels ending with ":"
        if re.match(r"^\[[A-Z ]+PRIORITY\]$", line) or (
            line.endswith(":") and len(line) <= 60 and not line.startswith("-")
        ):
            story.append(
                _WrappedBlock(
                    line,
                    bold_font,
                    9.2,
                    13.5,
                    color_body,
                    content_width,
                    space_before=6.0,
                    space_after=3.0,
                    keep_with_next=True,
                )
            )
            continue

        # Bullet items ("- item", "* item", "• item") with hanging indent & clean gap
        bullet_match = re.match(r"^(?:[-*\u2022])\s+(.+)$", line)
        if bullet_match:
            story.append(
                _WrappedBlock(
                    bullet_match.group(1).strip(),
                    regular_font,
                    9.2,
                    14.0,
                    color_body,
                    content_width,
                    left_indent=15.0,
                    prefix=bullet_glyph,
                    prefix_font=bold_font,
                    prefix_size=9.5,
                    prefix_color=color_brand,
                    prefix_x=3.5,
                    space_before=1.0,
                    space_after=3.5,
                )
            )
            continue

        # Numbered clarification questions ("1. (Category) Question...")
        num_match = re.match(r"^(\d+\.)\s+(.+)$", line)
        if num_match:
            story.append(
                _WrappedBlock(
                    num_match.group(2).strip(),
                    regular_font,
                    9.2,
                    14.0,
                    color_body,
                    content_width,
                    left_indent=18.0,
                    prefix=num_match.group(1),
                    prefix_font=bold_font,
                    prefix_size=8.8,
                    prefix_color=color_sub,
                    prefix_x=2.0,
                    space_before=1.0,
                    space_after=4.5,
                )
            )
            continue

        # Split any inline bullet accidentally placed after prose (e.g. "...place orders • The development team...")
        if re.search(r"\s+[\u2022]\s+", line):
            segments = [seg.strip() for seg in re.split(r"\s+[\u2022]\s+", line) if seg.strip()]
            for seg_idx, seg in enumerate(segments):
                if seg_idx == 0:
                    story.append(
                        _WrappedBlock(seg, regular_font, 9.2, 14.0, color_body, content_width, space_after=3.5)
                    )
                else:
                    story.append(
                        _WrappedBlock(
                            seg,
                            regular_font,
                            9.2,
                            14.0,
                            color_body,
                            content_width,
                            left_indent=15.0,
                            prefix=bullet_glyph,
                            prefix_font=bold_font,
                            prefix_size=9.5,
                            prefix_color=color_brand,
                            prefix_x=3.5,
                            space_before=1.0,
                            space_after=3.5,
                        )
                    )
            continue

        story.append(
            _WrappedBlock(
                line,
                regular_font,
                9.2,
                14.0,
                color_body,
                content_width,
                space_after=4.0,
            )
        )

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return buffer.getvalue()
