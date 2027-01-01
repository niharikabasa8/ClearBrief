"""Configurable AI service with strict JSON validation and rule-based fallback.

Supports any OpenAI-compatible chat completions endpoint or Google Gemini REST API
configured strictly through environment variables. Never hardcodes secrets.
Falls back cleanly to backend.analyzer.analyze_request_rule_based on any missing
key, disabled mode, network/timeout failure, HTTP error, or invalid JSON output.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

from backend.analyzer import (
    analyze_request_rule_based,
    compute_clarity_metrics,
    evaluate_coverage,
)
from backend.validators import validate_ai_analysis_schema

SYSTEM_PROMPT = """You are ClearBrief, a senior software requirements analyst.
Analyze the client's project request strictly and conservatively.

CRITICAL RULES:
1. Extract ONLY explicitly stated facts from the client request.
2. NEVER invent, guess, or assume missing features, pages, target audiences, budgets, deadlines, tech stacks, responsibilities, or acceptance criteria.
3. For vague_phrases, only quote exact phrases that literally appear in the client request.
4. Check for missing information across: Target audience, Website pages, Required features, Content requirements, Budget, Deadline, Technology preferences, Responsibilities, Definition of done.
5. Prioritize clarification_questions strictly as "High", "Medium", or "Low".
6. Return ONLY a single valid JSON object (no markdown commentary) with this exact schema:
{
  "summary": "1-2 sentence objective summary grounded only in the client request",
  "requirements": {
    "confirmed_requirements": ["..."],
    "requested_features": ["..."],
    "deliverables": ["..."],
    "pages": ["..."],
    "deadlines": ["..."],
    "constraints": ["..."],
    "responsibilities": ["..."]
  },
  "vague_phrases": [
    {
      "phrase": "exact quote from input",
      "category": "Visual Design | Scope | Timeline | Performance | Usability | Budget | Technical",
      "explanation": "why it is ambiguous",
      "why_clarification_needed": "impact on scope, cost, schedule, or testing"
    }
  ],
  "missing_information": [
    {
      "category": "Target audience | Website pages | Required features | Content requirements | Budget | Deadline | Technology preferences | Responsibilities | Definition of done",
      "status": "Missing | Partially Provided",
      "reason": "why this detail is missing or partially provided"
    }
  ],
  "clarification_questions": [
    {
      "priority": "High | Medium | Low",
      "category": "short category label",
      "question": "specific, practical question to ask the client"
    }
  ]
}"""


def get_ai_config() -> dict[str, Any]:
    """Read AI configuration strictly from environment variables."""
    provider = os.getenv("AI_PROVIDER", "openai_compatible").strip().lower()
    api_key = os.getenv("AI_API_KEY", "").strip()
    base_url = os.getenv("AI_API_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    model = os.getenv("AI_MODEL", "gpt-4o-mini").strip()

    raw_timeout = os.getenv("AI_TIMEOUT_SECONDS", "15").strip()
    try:
        timeout = max(3, min(60, int(raw_timeout)))
    except ValueError:
        timeout = 15

    enabled = provider != "disabled" and bool(api_key)
    return {
        "provider": provider if provider in {"openai_compatible", "gemini", "disabled"} else "openai_compatible",
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
        "timeout": timeout,
        "configured": enabled,
    }


def get_public_ai_status() -> dict[str, Any]:
    """Return non-sensitive AI configuration metadata safe for UI and health checks."""
    cfg = get_ai_config()
    return {
        "ai_configured": cfg["configured"],
        "ai_provider": cfg["provider"] if cfg["configured"] else "rule_based",
        "ai_model": cfg["model"] if cfg["configured"] else None,
    }


def _extract_json_object(raw_content: str) -> Any:
    """Parse JSON from raw LLM text, stripping optional markdown fences."""
    cleaned = raw_content.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    elif not cleaned.startswith("{"):
        brace_match = re.search(r"(\{.*\})", cleaned, flags=re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1).strip()
    return json.loads(cleaned)


def _call_openai_compatible(project_request: str, cfg: dict[str, Any]) -> str:
    """Call an OpenAI-compatible /chat/completions endpoint."""
    endpoint = f"{cfg['base_url']}/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["model"],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Analyze this client project request:\n\n{project_request}",
            },
        ],
    }

    response = requests.post(endpoint, headers=headers, json=payload, timeout=cfg["timeout"])
    response.raise_for_status()
    body = response.json()
    choices = body.get("choices")
    if not choices or not isinstance(choices, list):
        raise ValueError("AI provider response did not include 'choices'.")
    content = choices[0].get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("AI provider returned empty message content.")
    return content


def _call_gemini(project_request: str, cfg: dict[str, Any]) -> str:
    """Call Google Gemini generateContent REST API."""
    model_name = cfg["model"] or "gemini-2.0-flash"
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent"
    )
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": cfg["api_key"],
    }
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [
            {
                "parts": [
                    {
                        "text": f"Analyze this client project request:\n\n{project_request}",
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    response = requests.post(endpoint, headers=headers, json=payload, timeout=cfg["timeout"])
    response.raise_for_status()
    body = response.json()
    candidates = body.get("candidates")
    if not candidates or not isinstance(candidates, list):
        raise ValueError("Gemini response did not include 'candidates'.")
    parts = candidates[0].get("content", {}).get("parts", [])
    if not parts or not isinstance(parts[0].get("text"), str):
        raise ValueError("Gemini response returned empty text content.")
    return parts[0]["text"]


def _build_grounded_coverage(
    project_request: str,
    ai_result: dict[str, Any],
) -> list[dict[str, str]]:
    """Compute canonical 9-dimension coverage consistent with AI missing items."""
    rule_coverage, _ = evaluate_coverage(
        project_request,
        ai_result["requirements"],
        ai_result["vague_phrases"],
    )
    ai_missing_map = {
        item["category"].strip().lower(): item
        for item in ai_result["missing_information"]
    }
    merged_coverage: list[dict[str, str]] = []
    for item in rule_coverage:
        key = item["category"].lower()
        if key in ai_missing_map:
            merged_coverage.append(
                {
                    "category": item["category"],
                    "status": ai_missing_map[key]["status"],
                    "reason": ai_missing_map[key]["reason"],
                }
            )
        else:
            merged_coverage.append(item)
    return merged_coverage


def analyze_with_fallback(
    project_request: str,
    use_ai: bool = True,
) -> dict[str, Any]:
    """Run AI-assisted analysis when configured and enabled, else rule-based fallback.

    Always returns a complete, validated analysis dictionary with honest metadata:
    - engine_mode: 'ai_assisted' or 'rule_based'
    - ai_used: bool
    - fallback_reason: string (empty when AI succeeded or AI was intentionally disabled)
    - notice: user-facing explanation of the analysis engine used
    """
    cfg = get_ai_config()

    if not use_ai:
        analysis = analyze_request_rule_based(project_request)
        analysis["engine_mode"] = "rule_based"
        analysis["ai_used"] = False
        analysis["fallback_reason"] = ""
        analysis["notice"] = "Analyzed using ClearBrief's deterministic rule-based engine (AI disabled by user)."
        return analysis

    if not cfg["configured"]:
        analysis = analyze_request_rule_based(project_request)
        analysis["engine_mode"] = "rule_based"
        analysis["ai_used"] = False
        analysis["fallback_reason"] = "AI API key not configured."
        analysis["notice"] = (
            "Analyzed using ClearBrief's rule-based engine. "
            "Configure AI_API_KEY in .env to enable optional LLM-assisted analysis."
        )
        return analysis

    try:
        if cfg["provider"] == "gemini":
            raw_content = _call_gemini(project_request, cfg)
        else:
            raw_content = _call_openai_compatible(project_request, cfg)

        parsed = _extract_json_object(raw_content)
        is_valid, validated, schema_error = validate_ai_analysis_schema(parsed, project_request)
        if not is_valid or validated is None:
            raise ValueError(f"AI JSON validation failed: {schema_error}")

        coverage = _build_grounded_coverage(project_request, validated)
        validated["missing_information"] = [
            item for item in coverage if item["status"] != "Provided"
        ]
        metrics = compute_clarity_metrics(
            validated["requirements"],
            validated["vague_phrases"],
            coverage,
        )

        validated["coverage"] = coverage
        validated["metrics"] = metrics
        validated["engine_mode"] = "ai_assisted"
        validated["ai_used"] = True
        validated["fallback_reason"] = ""
        validated["notice"] = f"Analyzed using AI-assisted mode ({cfg['model']}) with strict schema validation."
        return validated

    except requests.exceptions.Timeout:
        reason = f"AI service timed out after {cfg['timeout']}s."
    except requests.exceptions.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        reason = f"AI service returned HTTP {status_code}."
    except requests.exceptions.RequestException:
        reason = "AI service could not be reached due to a network error."
    except (json.JSONDecodeError, ValueError) as exc:
        reason = str(exc) if str(exc) else "AI service returned invalid structured JSON."
    except Exception:
        reason = "AI service encountered an unexpected error."

    fallback = analyze_request_rule_based(project_request)
    fallback["engine_mode"] = "rule_based"
    fallback["ai_used"] = False
    fallback["fallback_reason"] = reason
    fallback["notice"] = f"{reason} Switched automatically to ClearBrief's rule-based fallback engine."
    return fallback
