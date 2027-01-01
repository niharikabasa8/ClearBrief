"""Input and AI response validation utilities for ClearBrief."""

from __future__ import annotations

import os
import re
from typing import Any

DEFAULT_MAX_LENGTH = 10000
MIN_REQUEST_LENGTH = 5

REQUIREMENT_KEYS = (
    "confirmed_requirements",
    "requested_features",
    "deliverables",
    "deadlines",
    "constraints",
    "responsibilities",
)

ALLOWED_PRIORITIES = {"High", "Medium", "Low"}
ALLOWED_MISSING_STATUSES = {"Missing", "Partially Provided", "Needs Clarification"}
NORMALIZED_STATUS_MAP = {
    "missing": "Missing",
    "partially provided": "Partially Provided",
    "needs clarification": "Partially Provided",
    "partial": "Partially Provided",
    "provided": "Provided",
}


def get_max_request_length() -> int:
    """Return configured maximum project request length from environment."""
    raw = os.getenv("MAX_REQUEST_LENGTH", str(DEFAULT_MAX_LENGTH)).strip()
    try:
        value = int(raw)
        return value if value >= 100 else DEFAULT_MAX_LENGTH
    except ValueError:
        return DEFAULT_MAX_LENGTH


def validate_request_payload(payload: Any) -> tuple[bool, dict[str, Any], str]:
    """Validate incoming JSON payload for the /api/analyze endpoint."""
    if not isinstance(payload, dict):
        return (
            False,
            {},
            "Invalid request format. Expected a JSON object containing 'project_request'.",
        )

    if "project_request" not in payload:
        return (
            False,
            {},
            "Missing 'project_request' field. Please paste a client project description.",
        )

    raw_text = payload.get("project_request")
    is_valid, cleaned_text, error = validate_project_request(raw_text)
    if not is_valid:
        return False, {}, error

    use_ai = payload.get("use_ai", True)
    if not isinstance(use_ai, bool):
        use_ai = True

    return True, {"project_request": cleaned_text, "use_ai": use_ai}, ""


def validate_project_request(
    text: Any, max_length: int | None = None
) -> tuple[bool, str, str]:
    """Validate and normalize a raw project request string.

    Returns (is_valid, cleaned_text, error_message).
    """
    limit = max_length if max_length is not None else get_max_request_length()

    if text is None:
        return (
            False,
            "",
            "Please enter a client project request before analyzing.",
        )

    if not isinstance(text, str):
        return (
            False,
            "",
            "Project request must be plain text.",
        )

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    if not normalized:
        return (
            False,
            "",
            "Project request cannot be empty. Paste a client description or load the sample request.",
        )

    if len(normalized) > limit:
        return (
            False,
            "",
            f"Project request is too long ({len(normalized):,} characters). "
            f"Please keep it under {limit:,} characters.",
        )

    if not re.search(r"[A-Za-z0-9]", normalized):
        return (
            False,
            "",
            "Project request must contain readable text, not only punctuation or symbols.",
        )

    if len(normalized) < MIN_REQUEST_LENGTH:
        return (
            False,
            "",
            f"Project request is too short. Please provide at least {MIN_REQUEST_LENGTH} characters describing the project.",
        )

    words = re.findall(r"[A-Za-z0-9]+", normalized)
    if len(words) < 2:
        return (
            False,
            "",
            "Please provide at least a couple of words describing what the client wants to build.",
        )

    # Collapse excessive blank lines while preserving readable structure.
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return True, normalized, ""


def _clean_string_list(value: Any, max_items: int = 40) -> list[str]:
    """Validate and deduplicate a list of non-empty strings."""
    if not isinstance(value, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            continue
        cleaned = " ".join(item.split()).strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned[:400])
        if len(result) >= max_items:
            break
    return result


def validate_ai_analysis_schema(
    data: Any, original_text: str
) -> tuple[bool, dict[str, Any] | None, str]:
    """Strictly validate AI-generated analysis JSON against ClearBrief's schema.

    Also verifies that detected vague phrases actually exist in the original
    client request so the AI cannot fabricate quotes.
    """
    if not isinstance(data, dict):
        return False, None, "AI response was not a JSON object."

    req_raw = data.get("requirements")
    if not isinstance(req_raw, dict):
        return False, None, "AI response is missing a valid 'requirements' object."

    requirements: dict[str, list[str]] = {}
    for key in REQUIREMENT_KEYS:
        val = req_raw.get(key)
        if val is None or not isinstance(val, list):
            return False, None, f"AI response 'requirements.{key}' must be a list."
        requirements[key] = _clean_string_list(val)
    pages_raw = req_raw.get("pages")
    requirements["pages"] = _clean_string_list(pages_raw) if isinstance(pages_raw, list) else []

    vague_raw = data.get("vague_phrases")
    if not isinstance(vague_raw, list):
        return False, None, "AI response 'vague_phrases' must be a list."

    lower_source = original_text.lower()
    vague_phrases: list[dict[str, Any]] = []
    seen_phrases: set[str] = set()
    for item in vague_raw:
        if not isinstance(item, dict):
            return False, None, "Each item in 'vague_phrases' must be an object."
        phrase = item.get("phrase")
        explanation = item.get("explanation")
        why = item.get("why_clarification_needed")
        if not all(isinstance(x, str) and x.strip() for x in (phrase, explanation, why)):
            return (
                False,
                None,
                "Each vague phrase entry must include 'phrase', 'explanation', and 'why_clarification_needed'.",
            )
        clean_phrase = phrase.strip()
        phrase_key = clean_phrase.lower()
        # Grounding check: only accept vague phrases present in source text.
        if phrase_key not in lower_source or phrase_key in seen_phrases:
            continue
        seen_phrases.add(phrase_key)
        count = len(re.findall(re.escape(clean_phrase), original_text, flags=re.IGNORECASE))
        category = item.get("category")
        clean_category = (
            category.strip()[:60]
            if isinstance(category, str) and category.strip()
            else "Ambiguity"
        )
        vague_phrases.append(
            {
                "phrase": clean_phrase,
                "category": clean_category,
                "explanation": " ".join(explanation.split()).strip()[:400],
                "why_clarification_needed": " ".join(why.split()).strip()[:400],
                "count": max(1, count),
            }
        )

    missing_raw = data.get("missing_information")
    if not isinstance(missing_raw, list):
        return False, None, "AI response 'missing_information' must be a list."

    missing_information: list[dict[str, str]] = []
    seen_missing: set[str] = set()
    for item in missing_raw:
        if not isinstance(item, dict):
            return False, None, "Each item in 'missing_information' must be an object."
        category = item.get("category")
        reason = item.get("reason")
        status = item.get("status", "Missing")
        if not isinstance(category, str) or not category.strip():
            return False, None, "Missing information items require a 'category'."
        if not isinstance(reason, str) or not reason.strip():
            return False, None, "Missing information items require a 'reason'."
        status_raw = str(item.get("status", "Missing")).strip().lower()
        status = NORMALIZED_STATUS_MAP.get(status_raw, "Missing")
        if status == "Provided":
            continue
        cat_key = category.strip().lower()
        if cat_key in seen_missing:
            continue
        seen_missing.add(cat_key)
        missing_information.append(
            {
                "category": category.strip()[:80],
                "status": status,
                "reason": " ".join(reason.split()).strip()[:400],
            }
        )

    questions_raw = data.get("clarification_questions")
    if not isinstance(questions_raw, list):
        return False, None, "AI response 'clarification_questions' must be a list."

    clarification_questions: list[dict[str, str]] = []
    seen_questions: set[str] = set()
    for item in questions_raw:
        if not isinstance(item, dict):
            return False, None, "Each clarification question must be an object."
        priority = item.get("priority")
        question = item.get("question")
        category = item.get("category", "General")
        if not isinstance(priority, str) or priority.strip().title() not in ALLOWED_PRIORITIES:
            return False, None, "Each question priority must be High, Medium, or Low."
        if not isinstance(question, str) or not question.strip():
            return False, None, "Each clarification question must include text."
        clean_q = " ".join(question.split()).strip()[:400]
        q_key = clean_q.lower()
        if q_key in seen_questions:
            continue
        seen_questions.add(q_key)
        clarification_questions.append(
            {
                "priority": priority.strip().title(),
                "category": category.strip()[:80] if isinstance(category, str) and category.strip() else "General",
                "question": clean_q,
            }
        )

    summary_raw = data.get("summary")
    summary = (
        " ".join(summary_raw.split()).strip()[:600]
        if isinstance(summary_raw, str) and summary_raw.strip()
        else ""
    )

    validated = {
        "requirements": requirements,
        "vague_phrases": vague_phrases,
        "missing_information": missing_information,
        "clarification_questions": clarification_questions,
        "summary": summary,
    }
    return True, validated, ""


def validate_pdf_export_payload(payload: Any) -> tuple[bool, dict[str, str], str]:
    """Validate payload for POST /api/export/pdf."""
    if not isinstance(payload, dict):
        return False, {}, "Invalid export payload. Expected a JSON object."

    brief_text = payload.get("brief_text")
    if not isinstance(brief_text, str) or not brief_text.strip():
        return False, {}, "Project brief text cannot be empty when exporting to PDF."

    normalized_text = brief_text.replace("\r\n", "\n").replace("\r", "\n")
    if len(normalized_text) > 100_000:
        return False, {}, "Project brief text is too large to export as PDF."

    title = payload.get("title", "ClearBrief Project Brief")
    if not isinstance(title, str) or not title.strip():
        title = "ClearBrief Project Brief"

    engine_label = payload.get("engine_label", "")
    if not isinstance(engine_label, str):
        engine_label = ""

    return (
        True,
        {
            "brief_text": normalized_text,
            "title": " ".join(title.split())[:120],
            "engine_label": " ".join(engine_label.split())[:80],
        },
        "",
    )
