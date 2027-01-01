"""ClearBrief Flask web application.

Built by Team NEXGEN MINDS for the MeetAndHack Hackathon Final Round.
Converts vague client project requests into clear, structured, editable project briefs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request

from backend.ai_service import analyze_with_fallback, get_public_ai_status
from backend.brief_generator import build_structured_brief, generate_brief_pdf_bytes
from backend.validators import (
    get_max_request_length,
    validate_pdf_export_payload,
    validate_request_payload,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

SAMPLE_REQUESTS: dict[str, dict[str, str]] = {
    "vague": {
        "id": "vague",
        "label": "Vague Website Request",
        "text": "Build a modern website quickly with all important features. It should look professional, attractive, simple, and user-friendly, and load fast.",
    },
    "booking": {
        "id": "booking",
        "label": "Clinic Booking Portal",
        "text": (
            "We need a clean, modern web app for a local dental clinic to let patients book appointments online. "
            "Include Home, Services, Contact, and Booking pages, plus a contact form and email alerts. "
            "We want it launched ASAP on a reasonable budget. Our team will provide the clinic logo and doctor bios."
        ),
    },
    "ecommerce": {
        "id": "ecommerce",
        "label": "Detailed E-Commerce",
        "text": (
            "Build an online store for young runners using React and Flask with PostgreSQL. "
            "Required pages: Home, Products, Cart, Checkout, About, Contact, and FAQ. "
            "Must include user authentication, shopping cart, Stripe payment integration, search and filtering, "
            "order tracking, mobile-responsive layout, and an admin dashboard. "
            "Budget is $8,000 and deadline is by March 30, 2027. "
            "Client will provide product photos, brand guidelines, and copy. "
            "Definition of done: all tests passing, Lighthouse score >= 90, and client UAT sign-off."
        ),
    },
}


def create_app() -> Flask:
    """Application factory for ClearBrief."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "frontend" / "templates"),
        static_folder=str(BASE_DIR / "frontend" / "static"),
    )
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "clearbrief-dev-secret-key")
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024  # 256 KB safety limit

    @app.route("/", methods=["GET"])
    def index() -> str:
        ai_status = get_public_ai_status()
        return render_template(
            "index.html",
            ai_status=ai_status,
            max_request_length=get_max_request_length(),
            sample_requests=list(SAMPLE_REQUESTS.values()),
        )

    @app.route("/api/health", methods=["GET"])
    def health() -> tuple[Any, int]:
        ai_status = get_public_ai_status()
        return (
            jsonify(
                {
                    "status": "ok",
                    "app": "ClearBrief",
                    "team": "NEXGEN MINDS",
                    "version": "1.0.0",
                    **ai_status,
                }
            ),
            200,
        )

    @app.route("/api/sample", methods=["GET"])
    def get_sample() -> tuple[Any, int]:
        preset = request.args.get("preset", "vague").strip().lower()
        sample = SAMPLE_REQUESTS.get(preset, SAMPLE_REQUESTS["vague"])
        return (
            jsonify(
                {
                    "sample": sample,
                    "samples": list(SAMPLE_REQUESTS.values()),
                }
            ),
            200,
        )

    @app.route("/api/analyze", methods=["POST"])
    def analyze() -> tuple[Any, int]:
        if not request.is_json:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Request Content-Type must be application/json.",
                    }
                ),
                415,
            )

        payload = request.get_json(silent=True)
        is_valid, cleaned, error = validate_request_payload(payload)
        if not is_valid:
            status_code = 413 if "too long" in error.lower() else 400
            return jsonify({"success": False, "error": error}), status_code

        project_request = cleaned["project_request"]
        use_ai = cleaned["use_ai"]

        analysis = analyze_with_fallback(project_request, use_ai=use_ai)
        brief = build_structured_brief(project_request, analysis)

        return (
            jsonify(
                {
                    "success": True,
                    "original_request": project_request,
                    "analysis": analysis,
                    "brief": brief,
                }
            ),
            200,
        )

    @app.route("/api/export/pdf", methods=["POST"])
    def export_pdf() -> Any:
        if not request.is_json:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Request Content-Type must be application/json.",
                    }
                ),
                415,
            )

        payload = request.get_json(silent=True)
        is_valid, cleaned, error = validate_pdf_export_payload(payload)
        if not is_valid:
            return jsonify({"success": False, "error": error}), 400

        try:
            pdf_bytes = generate_brief_pdf_bytes(
                brief_text=cleaned["brief_text"],
                title=cleaned["title"],
                engine_label=cleaned["engine_label"],
            )
        except Exception:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Failed to generate PDF document. Please try downloading TXT instead.",
                    }
                ),
                500,
            )

        filename = "ClearBrief_Project_Brief.pdf"
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    @app.errorhandler(404)
    def handle_404(error: Any) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "API endpoint not found."}), 404
        return render_template(
            "index.html",
            ai_status=get_public_ai_status(),
            max_request_length=get_max_request_length(),
            sample_requests=list(SAMPLE_REQUESTS.values()),
        ), 404

    @app.errorhandler(405)
    def handle_405(error: Any) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "HTTP method not allowed."}), 405
        return "Method Not Allowed", 405

    @app.errorhandler(413)
    def handle_413(error: Any) -> Any:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Request payload exceeds the maximum allowed size.",
                }
            ),
            413,
        )

    @app.errorhandler(500)
    def handle_500(error: Any) -> Any:
        if request.path.startswith("/api/"):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "An unexpected server error occurred. Please try again.",
                    }
                ),
                500,
            )
        return "Internal Server Error", 500

    return app


app = create_app()

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").strip().lower() == "true"
    app.run(host=host, port=port, debug=debug)
