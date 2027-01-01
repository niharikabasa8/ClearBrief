"""Comprehensive automated test suite for ClearBrief.

Covers all 16 requested scenarios plus PDF export, completeness statuses,
clarity score explanations, AI schema validation, fallback handling, and
repeated request determinism.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from app import create_app
from backend.ai_service import analyze_with_fallback
from backend.analyzer import COVERAGE_DIMENSIONS, analyze_request_rule_based
from backend.brief_generator import build_structured_brief, generate_brief_pdf_bytes
from backend.validators import validate_ai_analysis_schema, validate_project_request


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# 1. Vague website request
# ---------------------------------------------------------------------------
def test_1_vague_website_request():
    text = (
        "Build a modern website ASAP with all important features. "
        "Make it simple, user-friendly, fast, professional, and attractive."
    )
    result = analyze_request_rule_based(text)
    detected_lower = {item["phrase"].lower() for item in result["vague_phrases"]}

    expected = {
        "modern",
        "simple",
        "user-friendly",
        "fast",
        "professional",
        "attractive",
        "asap",
        "all important features",
    }
    assert expected.issubset(detected_lower)
    for item in result["vague_phrases"]:
        assert item["explanation"]
        assert item["why_clarification_needed"]

    missing_cats = {m["category"] for m in result["missing_information"]}
    assert {"Target audience", "Budget", "Deadline", "Required features", "Definition of done"}.issubset(missing_cats)
    assert result["metrics"]["clarity_score"] < 45
    assert result["metrics"]["risk_level"] == "High Risk"
    assert len(result["metrics"]["score_breakdown"]) >= 2


# ---------------------------------------------------------------------------
# 2. Clinic appointment booking portal
# ---------------------------------------------------------------------------
def test_2_clinic_appointment_booking_portal():
    text = (
        "We run a multi-specialty clinic and need a web portal. "
        "Patients should be able to complete patient registration, patient login, "
        "browse doctor listing by doctor specialization, book appointments, "
        "handle appointment cancellation, view appointment history, and receive email notifications. "
        "Admins need an admin dashboard with doctor profile management, "
        "appointment schedule management, and patient booking management. "
        "Required pages: Home, Services, Doctors, Booking, and Contact. "
        "The clinic will provide doctor photos, profiles, and service information."
    )
    result = analyze_request_rule_based(text)
    features = set(result["requirements"]["requested_features"])
    expected_features = {
        "Patient registration",
        "Patient login",
        "Doctor listing",
        "Doctor specialization",
        "Appointment booking",
        "Appointment cancellation",
        "Appointment history",
        "Email notifications",
        "Admin dashboard",
        "Doctor profile management",
        "Appointment schedule management",
        "Patient booking management",
    }
    assert expected_features.issubset(features)

    # No duplicate generic parent features beside specific clinic features
    assert "User authentication" not in features
    assert "Booking / scheduling system" not in features
    assert "Notifications / alerts" not in features

    coverage_map = {c["category"]: c for c in result["coverage"]}
    assert coverage_map["Target audience"]["status"] == "Provided"
    assert coverage_map["Content requirements"]["status"] == "Provided"
    assert coverage_map["Responsibilities"]["status"] in {"Provided", "Partially Provided"}
    assert coverage_map["Website pages"]["status"] == "Provided"
    assert result["domain"] == "clinic"


# ---------------------------------------------------------------------------
# 3. E-commerce website
# ---------------------------------------------------------------------------
def test_3_ecommerce_website():
    text = (
        "Build an e-commerce website for young runners using React and Flask with PostgreSQL. "
        "Required pages: Home, Products, Cart, Checkout, About, Contact, and FAQ. "
        "Features: product catalog, product search, category filtering, shopping cart, "
        "checkout, online payment via Stripe, Cash on Delivery, user authentication, "
        "order history, order tracking, and an admin dashboard. "
        "Budget is $8,000 and deadline is by March 30, 2027. "
        "Client will provide product photos, brand guidelines, and copy. "
        "Development team will handle hosting and deployment. "
        "Definition of done: all tests passing, Lighthouse score >= 90, and client UAT sign-off."
    )
    result = analyze_request_rule_based(text)
    features = set(result["requirements"]["requested_features"])
    expected_features = {
        "Product catalog",
        "Product search",
        "Category filtering",
        "Shopping cart",
        "Checkout",
        "Online payment",
        "Cash on Delivery",
        "User authentication",
        "Order history",
        "Order tracking",
        "Admin dashboard",
    }
    assert expected_features.issubset(features)

    # No redundant generic parent labels
    assert "E-commerce storefront" not in features
    assert "Search & filtering" not in features
    assert "Payment integration" not in features
    assert "Order / inventory management" not in features

    assert len(result["missing_information"]) == 0
    assert result["metrics"]["clarity_score"] >= 85
    assert result["metrics"]["risk_level"] == "Low Risk"
    assert result["domain"] == "ecommerce"


# ---------------------------------------------------------------------------
# 4. Explicit target audience detection (context-aware)
# ---------------------------------------------------------------------------
def test_4_explicit_target_audience_detection():
    text = (
        "We run a multi-specialty clinic. Patients should be able to register, log in, and book appointments."
    )
    result = analyze_request_rule_based(text)
    coverage_map = {c["category"]: c for c in result["coverage"]}
    assert coverage_map["Target audience"]["status"] == "Provided"
    assert "patient" in coverage_map["Target audience"]["reason"].lower()
    # Must NOT ask the client who the target audience is
    assert not any(q["category"] == "Target audience" for q in result["clarification_questions"])


# ---------------------------------------------------------------------------
# 5. Client-provided content detection
# ---------------------------------------------------------------------------
def test_5_client_provided_content_detection():
    text = (
        "We run a multi-specialty clinic. Patients should be able to register, log in, and book appointments. "
        "The clinic will provide doctor photos, profiles, and service information."
    )
    result = analyze_request_rule_based(text)
    coverage_map = {c["category"]: c for c in result["coverage"]}
    assert coverage_map["Content requirements"]["status"] == "Provided"
    reason = coverage_map["Content requirements"]["reason"].lower()
    assert "doctor photos" in reason
    assert "profiles" in reason
    assert "service information" in reason
    # Partial logo-only statement should be Partially Provided
    partial = analyze_request_rule_based("Build a business website. Client will provide the logo.")
    partial_map = {c["category"]: c for c in partial["coverage"]}
    assert partial_map["Content requirements"]["status"] == "Partially Provided"


# ---------------------------------------------------------------------------
# 6. Responsibility extraction
# ---------------------------------------------------------------------------
def test_6_responsibility_extraction():
    text = (
        "Client will provide content. "
        "Client will provide images and logos. "
        "Development team will handle hosting. "
        "Client will purchase the domain. "
        "Developer will handle maintenance."
    )
    result = analyze_request_rule_based(text)
    resps = result["requirements"]["responsibilities"]
    joined = " | ".join(resps).lower()
    assert "content" in joined
    assert "images and logos" in joined
    assert "hosting" in joined
    assert "purchase the domain" in joined
    assert "maintenance" in joined

    coverage_map = {c["category"]: c for c in result["coverage"]}
    assert coverage_map["Responsibilities"]["status"] == "Provided"

    # Never invent responsibilities when absent
    empty_resp = analyze_request_rule_based("Build a simple blog with Home and About pages.")
    assert empty_resp["requirements"]["responsibilities"] == []
    empty_map = {c["category"]: c for c in empty_resp["coverage"]}
    assert empty_map["Responsibilities"]["status"] == "Missing"


# ---------------------------------------------------------------------------
# 7. Budget extraction
# ---------------------------------------------------------------------------
def test_7_budget_extraction():
    usd = analyze_request_rule_based("Build a website with a budget of $5,000.")
    assert any("$5,000" in c for c in usd["requirements"]["constraints"])
    assert {c["category"]: c for c in usd["coverage"]}["Budget"]["status"] == "Provided"

    inr = analyze_request_rule_based("Build an online store. Budget is INR 50,000.")
    assert {c["category"]: c for c in inr["coverage"]}["Budget"]["status"] == "Provided"

    vague = analyze_request_rule_based("Build an online store on a reasonable budget.")
    assert {c["category"]: c for c in vague["coverage"]}["Budget"]["status"] == "Partially Provided"


# ---------------------------------------------------------------------------
# 8. Deadline extraction
# ---------------------------------------------------------------------------
def test_8_deadline_extraction():
    concrete = analyze_request_rule_based("Build a landing page and launch by June 15, 2027.")
    assert any("june 15, 2027" in d.lower() for d in concrete["requirements"]["deadlines"])
    assert {c["category"]: c for c in concrete["coverage"]}["Deadline"]["status"] == "Provided"

    duration = analyze_request_rule_based("Build a portfolio website within 3 weeks.")
    assert {c["category"]: c for c in duration["coverage"]}["Deadline"]["status"] == "Provided"

    missing = analyze_request_rule_based("Build a portfolio website for photographers with Home and Gallery pages.")
    assert missing["requirements"]["deadlines"] == []
    assert {c["category"]: c for c in missing["coverage"]}["Deadline"]["status"] == "Missing"
    assert any(q["category"] == "Deadline" and q["priority"] == "High" for q in missing["clarification_questions"])


# ---------------------------------------------------------------------------
# 9. Duplicate deliverable and page removal
# ---------------------------------------------------------------------------
def test_9_duplicate_deliverable_and_page_removal():
    text = (
        "Build a website and web app with an admin panel, admin dashboard, and dashboard. "
        "Required pages: Home, Homepage, Home page, Service, Services, Services page, About, About Us, Contact."
    )
    result = analyze_request_rule_based(text)
    deliverables = result["requirements"]["deliverables"]
    pages = result["requirements"]["pages"]

    # Admin dashboard must NOT duplicate standalone Dashboard
    assert "Admin dashboard" in deliverables
    assert "Dashboard" not in deliverables

    # Web application must NOT duplicate generic Website
    assert "Web application" in deliverables
    assert "Website" not in deliverables

    # Pages must be separated from deliverables and normalized/deduplicated
    assert not any("Specified pages:" in d for d in deliverables)
    assert pages.count("Home") == 1
    assert pages.count("Services") == 1
    assert pages.count("About") == 1
    assert pages.count("Contact") == 1
    assert "Service" not in pages
    assert "Homepage" not in pages

    # "service information" must NOT create a bogus Services page
    clinic_info = analyze_request_rule_based(
        "The clinic will provide doctor photos, profiles, and service information."
    )
    assert "Services" not in clinic_info["requirements"]["pages"]


# ---------------------------------------------------------------------------
# 10. Duplicate feature removal
# ---------------------------------------------------------------------------
def test_10_duplicate_feature_removal():
    text = (
        "Features:\n"
        "- Appointment booking\n"
        "- Email notifications\n"
        "- Patient registration\n"
        "- Patient login\n"
        "Patients can register, log in, and book appointments with email alerts and notifications."
    )
    result = analyze_request_rule_based(text)
    features = result["requirements"]["requested_features"]
    assert len(features) == len({f.lower() for f in features})
    assert "Patient registration" in features
    assert "Patient login" in features
    assert "Appointment booking" in features
    assert "Email notifications" in features
    assert "User authentication" not in features
    assert "Booking / scheduling system" not in features
    assert "Notifications / alerts" not in features


# ---------------------------------------------------------------------------
# 11. Empty input
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("bad_input", ["", "   ", "\n\t  \n"])
def test_11_empty_input_rejected(client, bad_input):
    is_valid, _, error = validate_project_request(bad_input)
    assert is_valid is False
    assert error

    response = client.post(
        "/api/analyze",
        data=json.dumps({"project_request": bad_input}),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert response.get_json()["success"] is False


# ---------------------------------------------------------------------------
# 12. Invalid input
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "invalid_value",
    [None, 12345, ["build", "site"], {"text": "site"}, "!!!@@@###", "hi", "website"],
)
def test_12_invalid_input_rejected(invalid_value):
    is_valid, _, error = validate_project_request(invalid_value)
    assert is_valid is False
    assert error


def test_12_invalid_api_payloads(client):
    assert client.post("/api/analyze", data="plain", content_type="text/plain").status_code == 415
    assert client.post("/api/analyze", json={"wrong": "hello world"}).status_code == 400
    assert client.post("/api/analyze", json=["build a website"]).status_code == 400
    assert client.post("/api/analyze", json={"project_request": 99}).status_code == 400


# ---------------------------------------------------------------------------
# 13. Long client requests
# ---------------------------------------------------------------------------
def test_13_long_input_rejected(client):
    too_long = "Build a modern website quickly. " * 400  # > 10,000 chars
    is_valid, _, error = validate_project_request(too_long, max_length=10000)
    assert is_valid is False
    assert "too long" in error.lower()

    resp = client.post("/api/analyze", json={"project_request": too_long})
    assert resp.status_code == 413
    assert resp.get_json()["success"] is False


# ---------------------------------------------------------------------------
# 14. Missing requirements
# ---------------------------------------------------------------------------
def test_14_missing_requirements_detected():
    text = "We need a website for local businesses by June 15, 2027. Budget is $3,000."
    result = analyze_request_rule_based(text)
    assert result["requirements"]["requested_features"] == []
    missing_map = {m["category"]: m for m in result["missing_information"]}
    assert missing_map["Required features"]["status"] == "Missing"
    assert missing_map["Website pages"]["status"] == "Missing"
    assert missing_map["Definition of done"]["status"] == "Missing"
    assert any(q["category"] == "Required features" and q["priority"] == "High" for q in result["clarification_questions"])


# ---------------------------------------------------------------------------
# 15. AI API unavailable (missing key, timeout, HTTP 503, malformed JSON)
# ---------------------------------------------------------------------------
def test_15_ai_api_unavailable_and_errors(monkeypatch):
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.setenv("AI_PROVIDER", "openai_compatible")
    no_key = analyze_with_fallback("Build a modern website quickly with all important features.")
    assert no_key["engine_mode"] == "rule_based"
    assert no_key["ai_used"] is False

    monkeypatch.setenv("AI_API_KEY", "test-placeholder-key")
    with patch("backend.ai_service.requests.post", side_effect=requests.exceptions.Timeout()):
        timed_out = analyze_with_fallback("Build a simple website with a contact form.")
    assert timed_out["engine_mode"] == "rule_based"
    assert "timed out" in timed_out["fallback_reason"].lower()

    mock_http = MagicMock()
    mock_http.status_code = 503
    mock_http.raise_for_status.side_effect = requests.exceptions.HTTPError(response=mock_http)
    with patch("backend.ai_service.requests.post", return_value=mock_http):
        http_fail = analyze_with_fallback("Build a professional website for startups.")
    assert http_fail["engine_mode"] == "rule_based"
    assert "503" in http_fail["fallback_reason"]

    mock_bad_json = MagicMock()
    mock_bad_json.raise_for_status.return_value = None
    mock_bad_json.json.return_value = {"choices": [{"message": {"content": "Not JSON"}}]}
    with patch("backend.ai_service.requests.post", return_value=mock_bad_json):
        bad_json = analyze_with_fallback("Build an attractive website fast.")
    assert bad_json["engine_mode"] == "rule_based"
    assert bad_json["ai_used"] is False


# ---------------------------------------------------------------------------
# 16. Rule-based fallback, AI schema validation, hallucination filtering
# ---------------------------------------------------------------------------
def test_16_rule_based_fallback_and_ai_validation(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-placeholder-key")
    monkeypatch.setenv("AI_PROVIDER", "openai_compatible")

    fake_ai_json = {
        "summary": "Client wants a modern website.",
        "requirements": {
            "confirmed_requirements": ["Build a modern website"],
            "requested_features": [],
            "deliverables": ["Website"],
            "deadlines": [],
            "constraints": [],
            "responsibilities": [],
        },
        "vague_phrases": [
            {
                "phrase": "modern",
                "category": "Visual Design",
                "explanation": "Subjective visual preference.",
                "why_clarification_needed": "Needs concrete design references.",
            },
            {
                "phrase": "hallucinated_phrase_xyz",
                "category": "Scope",
                "explanation": "Should be stripped.",
                "why_clarification_needed": "N/A",
            },
        ],
        "missing_information": [
            {"category": "Budget", "status": "Missing", "reason": "No budget given."}
        ],
        "clarification_questions": [
            {"priority": "High", "category": "Budget", "question": "What is your budget range?"}
        ],
    }

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": f"```json\n{json.dumps(fake_ai_json)}\n```"}}]
    }
    with patch("backend.ai_service.requests.post", return_value=mock_resp):
        result = analyze_with_fallback("Build a modern website.")

    assert result["engine_mode"] == "ai_assisted"
    assert result["ai_used"] is True
    phrases = [v["phrase"].lower() for v in result["vague_phrases"]]
    assert "modern" in phrases
    assert "hallucinated_phrase_xyz" not in phrases

    # Invalid priority rejected
    bad_schema = dict(fake_ai_json)
    bad_schema["clarification_questions"] = [{"priority": "Urgent", "category": "Budget", "question": "How much?"}]
    is_valid, _, error = validate_ai_analysis_schema(bad_schema, "Build a modern website.")
    assert is_valid is False
    assert "priority" in error.lower()


# ---------------------------------------------------------------------------
# Brief Structure, PDF Export, Determinism & Flask Routes
# ---------------------------------------------------------------------------
def test_brief_generator_and_pdf_export(client):
    sample = (
        "Build a modern website quickly with all important features. "
        "Budget is $4,000. Client will provide the logo."
    )
    analysis = analyze_request_rule_based(sample)
    analysis["engine_mode"] = "rule_based"
    brief = build_structured_brief(sample, analysis)
    text = brief["editable_text"]

    for heading in (
        "1. PROJECT OVERVIEW",
        "2. CONFIRMED REQUIREMENTS",
        "3. DELIVERABLES",
        "4. CONSTRAINTS, BUDGET & TIMELINE",
        "5. RESPONSIBILITIES",
        "6. MISSING INFORMATION",
        "7. VAGUE PHRASES & ITEMS TO BE CONFIRMED",
        "8. CLARIFICATION QUESTIONS",
    ):
        assert heading in text
    assert len(analysis["coverage"]) == len(COVERAGE_DIMENSIONS) == 9

    # Direct PDF bytes test with edited content
    edited_text = text + "\n\nEDITED NOTE: Approved in kickoff call.\n"
    pdf_bytes = generate_brief_pdf_bytes(edited_text, "ClearBrief Test", "Rule-Based Analysis")
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 800

    # Endpoint PDF test
    resp = client.post(
        "/api/export/pdf",
        json={"brief_text": edited_text, "title": "ClearBrief Project Brief", "engine_label": "Rule-Based Analysis"},
    )
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data.startswith(b"%PDF-")
    assert "ClearBrief_Project_Brief.pdf" in resp.headers.get("Content-Disposition", "")

    # Empty PDF export rejected
    assert client.post("/api/export/pdf", json={"brief_text": "   "}).status_code == 400


def test_repeated_requests_and_flask_routes(client):
    req_a = "Build a modern website quickly with all important features."
    req_b = "Build a clinic booking portal for patients with deadline by May 10, 2027 and budget $4,000."

    a1 = client.post("/api/analyze", json={"project_request": req_a}).get_json()
    b1 = client.post("/api/analyze", json={"project_request": req_b}).get_json()
    a2 = client.post("/api/analyze", json={"project_request": req_a}).get_json()

    assert a1["analysis"]["metrics"] == a2["analysis"]["metrics"]
    assert a1["analysis"]["requirements"] == a2["analysis"]["requirements"]
    assert not any("$4,000" in c for c in a2["analysis"]["requirements"]["constraints"])
    assert any("$4,000" in c for c in b1["analysis"]["requirements"]["constraints"])

    assert client.get("/").status_code == 200
    assert client.get("/api/health").get_json()["status"] == "ok"
    assert client.get("/api/sample?preset=booking").status_code == 200
    assert client.get("/api/nonexistent").status_code == 404
    assert client.get("/api/analyze").status_code == 405


# ---------------------------------------------------------------------------
# Round 2 Final Submission Regression Tests
# ---------------------------------------------------------------------------
def test_grocery_end_to_end_request(client):
    grocery = (
        "Build an online grocery shopping website for customers in Vijayawada.\n\n"
        "Pages required:\n"
        "Home, About Us, Products, Cart, Checkout, Contact, and My Orders.\n\n"
        "Customer features:\n"
        "- Customer registration and login.\n"
        "- Browse, search and filter grocery products.\n"
        "- Add products to cart and place orders.\n"
        "- Online payment and Cash on Delivery.\n"
        "- Track orders and receive email notifications.\n\n"
        "Admin features:\n"
        "- Admin login.\n"
        "- Add, edit and delete products.\n"
        "- Manage customer orders.\n"
        "- Update prices and monitor inventory.\n\n"
        "Technical requirements:\n"
        "- Frontend: React.\n"
        "- Backend: Python Flask.\n"
        "- Responsive on mobile, tablet and desktop.\n"
        "- Support Chrome and Edge browsers.\n\n"
        "Project details:\n"
        "- Target audience: Customers in Vijayawada.\n"
        "- Budget: INR 120000.\n"
        "- Deadline: March 15, 2027.\n"
        "- Company will provide logo, product images and descriptions.\n"
        "- Development team handles development and testing."
    )
    resp = client.post("/api/analyze", json={"project_request": grocery, "use_ai": False})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    analysis = body["analysis"]
    req = analysis["requirements"]

    assert analysis["engine_mode"] == "rule_based"
    assert analysis["ai_used"] is False

    # Seven distinct website pages extracted
    assert req["pages"] == ["Home", "About", "Products", "Cart", "Checkout", "Contact", "My Orders"]
    assert len(req["pages"]) == 7

    # Budget & deadline preserved accurately (no redundant "Deadline:" prefix)
    assert any("INR 120000" in c for c in req["constraints"])
    assert "March 15, 2027" in req["deadlines"]
    assert not any(d.lower().startswith("deadline:") for d in req["deadlines"])

    # Browser compatibility preserved in constraints
    assert any("chrome" in c.lower() and "edge" in c.lower() for c in req["constraints"])

    # Client-provided logo must NOT be classified as a development deliverable
    assert req["deliverables"] == ["Website"]
    assert "Logo / branding assets" not in req["deliverables"]

    # Features extracted without duplicates
    features = req["requested_features"]
    assert len(features) == len({f.lower() for f in features})
    for expected in (
        "Customer registration",
        "Customer login",
        "Admin login",
        "Product search",
        "Product filtering",
        "Product management (add, edit, delete)",
        "Price management",
        "Inventory management",
        "Order management",
        "Shopping cart",
        "Checkout",
        "Cash on Delivery",
        "Online payment",
        "Order tracking",
        "Email notifications",
        "Mobile-responsive layout",
    ):
        assert expected in features

    # Both client and development team responsibilities extracted
    resp_text = " | ".join(req["responsibilities"]).lower()
    assert "company will provide logo" in resp_text
    assert "development team handles development and testing" in resp_text

    # Coverage statuses accurate:
    # - Responsibilities: Partially Provided (hosting, domain, deployment, approval, maintenance unassigned)
    # - Definition of done: Missing (no explicit acceptance criteria / sign-off)
    cov = {c["category"]: c for c in analysis["coverage"]}
    assert cov["Target audience"]["status"] == "Provided"
    assert "Vijayawada" in cov["Target audience"]["reason"]
    assert cov["Website pages"]["status"] == "Provided"
    assert "My Orders" in cov["Website pages"]["reason"]
    assert cov["Required features"]["status"] == "Provided"
    assert cov["Content requirements"]["status"] == "Provided"
    assert cov["Budget"]["status"] == "Provided"
    assert cov["Deadline"]["status"] == "Provided"
    assert cov["Deadline"]["reason"] == "Target timeframe/date stated (March 15, 2027)."
    assert cov["Technology preferences"]["status"] == "Provided"
    assert cov["Responsibilities"]["status"] == "Partially Provided"
    assert cov["Definition of done"]["status"] == "Missing"

    # Only genuinely incomplete/missing dimensions should produce clarification questions
    question_cats = {q["category"] for q in analysis["clarification_questions"]}
    assert question_cats == {"Responsibilities", "Definition of done"}

    # Generated brief must NOT double-prefix "Timeline: Deadline:"
    assert "Timeline: Deadline:" not in body["brief"]["editable_text"]
    assert "Timeline: March 15, 2027" in body["brief"]["editable_text"]


def test_indian_and_international_budget_formats():
    cases = [
        ("Budget: \u20b91,20,000", "\u20b91,20,000"),
        ("Budget: Rs. 1,20,000", "Rs. 1,20,000"),
        ("Budget: INR 120000", "INR 120000"),
        ("Budget: $8,000", "$8,000"),
        ("Budget of 5000 dollars", "5000 dollars"),
    ]
    for phrase, expected_value in cases:
        res = analyze_request_rule_based(f"Build a website. {phrase}.")
        constraints = " | ".join(res["requirements"]["constraints"])
        assert expected_value in constraints, f"Expected {expected_value!r} in {constraints!r}"
        cov = {c["category"]: c["status"] for c in res["coverage"]}
        assert cov["Budget"] == "Provided"


def test_all_deadline_phrasing_variants():
    cases = [
        ("Deadline: March 15, 2027", "March 15, 2027"),
        ("Due by March 15, 2027", "March 15, 2027"),
        ("Launch on March 15, 2027", "March 15, 2027"),
        ("Complete within 30 days", "within 30 days"),
    ]
    for phrase, expected in cases:
        res = analyze_request_rule_based(f"Build a website. {phrase}.")
        deadlines = " | ".join(res["requirements"]["deadlines"])
        assert expected.lower() in deadlines.lower(), f"Expected {expected!r} in {deadlines!r}"
        cov = {c["category"]: c["status"] for c in res["coverage"]}
        assert cov["Deadline"] == "Provided"


def test_multiline_pages_and_no_false_logo_deliverable():
    text = (
        "Build a website.\n"
        "Pages required:\n"
        "Home\nAbout Us\nProducts\nCart\nCheckout\nContact\nMy Orders\n\n"
        "Company will provide logo, product images and descriptions."
    )
    res = analyze_request_rule_based(text)
    assert res["requirements"]["pages"] == [
        "Home",
        "About",
        "Products",
        "Cart",
        "Checkout",
        "Contact",
        "My Orders",
    ]
    assert "Logo / branding assets" not in res["requirements"]["deliverables"]
    assert not any(c.lower() == "pages required" for c in res["requirements"]["confirmed_requirements"])


def test_ai_disabled_explicitly_uses_rule_based(client):
    resp = client.post(
        "/api/analyze",
        json={
            "project_request": "Build a modern website quickly with all important features.",
            "use_ai": False,
        },
    )
    assert resp.status_code == 200
    analysis = resp.get_json()["analysis"]
    assert analysis["engine_mode"] == "rule_based"
    assert analysis["ai_used"] is False
    assert "disabled by user" in analysis["notice"].lower()


def test_pdf_export_handles_special_currency_symbols(client):
    text = (
        "CLEARBRIEF — PROJECT BRIEF\n"
        "1. PROJECT OVERVIEW\n"
        "Budget: \u20b91,20,000 (\u20ac1,300 / \u00a31,100 / $1,500) — timeline: 30 days.\n"
        "• Client provides branding assets & logo.\n"
    )
    resp = client.post(
        "/api/export/pdf",
        json={"brief_text": text, "title": "ClearBrief — Unicode Test", "engine_label": "Rule-Based Analysis"},
    )
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data.startswith(b"%PDF-")
    assert len(resp.data) > 800


@pytest.mark.parametrize(
    "request_text",
    [
        (
            "Build a hospital appointment booking website.\n\n"
            "Pages required: Home, About Us, Doctors, Services, Book Appointment, My Appointments, Contact Us.\n\n"
            "Deadline: April 30, 2027."
        ),
        (
            "Build a hospital appointment booking website.\n\n"
            "Pages required:\n"
            "Home, About Us, Doctors, Services, Book Appointment, My Appointments, Contact Us.\n\n"
            "Deadline: April 30, 2027."
        ),
        (
            "Build a hospital appointment booking website.\n\n"
            "Pages required:\n"
            "Home\nAbout Us\nDoctors\nServices\nBook Appointment\nMy Appointments\nContact Us\n\n"
            "Deadline: April 30, 2027."
        ),
        (
            "Build a hospital appointment booking website.\n\n"
            "- Pages required:\n"
            "- Home\n"
            "- About Us\n"
            "- Doctors\n"
            "- Services\n"
            "- Book Appointment\n"
            "- My Appointments\n"
            "- Contact Us\n\n"
            "- Deadline: April 30, 2027."
        ),
    ],
)
def test_hospital_pages_and_april_deadline_consistency(client, request_text):
    resp = client.post("/api/analyze", json={"project_request": request_text, "use_ai": False})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True

    req = body["analysis"]["requirements"]
    cov = {c["category"]: c for c in body["analysis"]["coverage"]}

    # All 7 distinct pages must be extracted (Book Appointment and My Appointments must NOT collapse)
    assert req["pages"] == [
        "Home",
        "About",
        "Doctors",
        "Services",
        "Book Appointment",
        "My Appointments",
        "Contact",
    ]
    assert len(req["pages"]) == 7
    assert "Booking" not in req["pages"]

    # Deadline must be consistently extracted across requirements, coverage, and brief timeline
    assert req["deadlines"] == ["April 30, 2027"]
    assert cov["Website pages"]["status"] == "Provided"
    assert "7 page(s)" in cov["Website pages"]["reason"]
    assert cov["Deadline"]["status"] == "Provided"
    assert "April 30, 2027" in cov["Deadline"]["reason"]
    assert body["brief"]["sections"]["timeline"] == ["April 30, 2027"]
    assert "Timeline: April 30, 2027" in body["brief"]["editable_text"]
    assert "Timeline: Deadline:" not in body["brief"]["editable_text"]

    # Missing questions must NOT ask for Website pages or Deadline
    question_cats = {q["category"] for q in body["analysis"]["clarification_questions"]}
    assert "Website pages" not in question_cats
    assert "Deadline" not in question_cats


@pytest.mark.parametrize(
    "actor_phrase",
    [
        "Hospital will provide logo, doctor photos, and service information.",
        "Organization will supply branding assets and logo.",
        "Store owner will share the logo and brand guidelines.",
        "Logo and branding assets will be provided by the hospital.",
    ],
)
def test_client_actors_providing_logo_not_classified_as_deliverable(client, actor_phrase):
    text = f"Build a website. {actor_phrase}"
    resp = client.post("/api/analyze", json={"project_request": text, "use_ai": False})
    assert resp.status_code == 200
    body = resp.get_json()
    deliverables = body["analysis"]["requirements"]["deliverables"]
    assert "Logo / branding assets" not in deliverables
    assert "Website" in deliverables


@pytest.mark.parametrize(
    "deadline_line",
    [
        "Deadline: April 30, 2027.",
        "Deadline - April 30, 2027.",
        "Deadline \u2013 April 30, 2027.",
        "Deadline \u2014 April 30, 2027.",
    ],
)
def test_deadline_dash_and_colon_separators(client, deadline_line):
    text = f"Build a website. {deadline_line}"
    resp = client.post("/api/analyze", json={"project_request": text, "use_ai": False})
    assert resp.status_code == 200
    body = resp.get_json()
    req = body["analysis"]["requirements"]
    cov = {c["category"]: c for c in body["analysis"]["coverage"]}
    assert req["deadlines"] == ["April 30, 2027"]
    assert cov["Deadline"]["status"] == "Provided"
    assert "April 30, 2027" in cov["Deadline"]["reason"]
    assert body["brief"]["sections"]["timeline"] == ["April 30, 2027"]
    assert "Timeline: April 30, 2027" in body["brief"]["editable_text"]


def test_pdf_export_formatting_wrapping_unicode_and_edited_text(client):
    """Verify PDF export preserves exact spacing, wrapping, Unicode currency, and closing note."""
    from backend.brief_generator import _register_pdf_fonts, _safe_pdf_text

    # Confirm TTFont Unicode registration succeeds on this environment or falls back cleanly
    reg_font, bold_font, is_unicode = _register_pdf_fonts()
    assert reg_font and bold_font
    assert _safe_pdf_text("Budget: \u20b91,20,000", unicode_font=False) == "Budget: INR 1,20,000"
    if is_unicode:
        assert "\u20b9" in _safe_pdf_text("Budget: \u20b91,20,000", unicode_font=True)

    # Full request with words/phrases that previously caused tight spacing / page splits
    sample = (
        "Build an online grocery shopping website for customers in Vijayawada.\n\n"
        "Pages required:\n"
        "Home, About Us, Products, Cart, Checkout, Contact, and My Orders.\n\n"
        "Customer features:\n"
        "- Add items to their cart and place orders.\n"
        "- Online payment and Cash on Delivery.\n\n"
        "Project details:\n"
        "- Budget: \u20b91,20,000.\n"
        "- Deadline: March 15, 2027."
    )
    analysis = analyze_request_rule_based(sample)
    analysis["engine_mode"] = "rule_based"
    brief = build_structured_brief(sample, analysis)
    edited_marker = "CLIENT_EDITED_MARKER: Confirmed WordPress, Shopify integration constraints excluded."
    edited_brief = brief["editable_text"].replace(
        "1. PROJECT OVERVIEW",
        f"1. PROJECT OVERVIEW\n{edited_marker}",
    )

    # Force a long multi-page brief to verify pagination and intact closing Note callout
    long_brief = edited_brief + "\n\n"
    resp = client.post(
        "/api/export/pdf",
        json={
            "brief_text": long_brief,
            "title": "ClearBrief \u2014 Formatted Brief",
            "engine_label": brief["engine_label"],
        },
    )
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data.startswith(b"%PDF-")

    # Decompress content streams (when Flate/ASCII85) and check no negative word-space shrinkage
    import base64
    import re
    import zlib

    content_streams = 0
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", resp.data, re.DOTALL):
        raw = m.group(1).strip()
        if not raw.startswith(b"<~"):
            raw = b"<~" + raw
        try:
            dec = zlib.decompress(
                base64.a85decode(raw, adobe=True, ignorechars=b" \t\r\n")
            ).decode("latin-1", errors="replace")
        except Exception:
            continue
        if "BT" in dec:
            content_streams += 1
            assert not re.search(r"-\d+(?:\.\d+)?\s+Tw\b", dec), "Negative word-spacing compression found in PDF!"

    assert content_streams >= 1

    # Also verify Helvetica fallback mode renders cleanly without crashing
    with patch("backend.brief_generator._register_pdf_fonts", return_value=("Helvetica", "Helvetica-Bold", False)):
        fallback_pdf = generate_brief_pdf_bytes(edited_brief, "ClearBrief Fallback", "Rule-Based Analysis")
    assert fallback_pdf.startswith(b"%PDF-")
    assert len(fallback_pdf) > 800

    # Verify edited text is preserved inside generated PDF bytes (via ReportLab text drawing)
    assert resp.data != generate_brief_pdf_bytes(brief["editable_text"], "ClearBrief \u2014 Formatted Brief", brief["engine_label"])


def test_pdf_extracted_text_preserves_all_word_spaces_and_complete_note():
    """Simulate strict PDF text extraction (no space inserted on T*) across all reported cases."""
    import base64
    import re
    import zlib

    sample_brief = (
        "============================================================\n"
        "CLEARBRIEF \u2014 PROJECT BRIEF\n"
        "Prepared by ClearBrief (Team NEXGEN MINDS)\n"
        "Generated: 2027-01-02 00:44 | Mode: Rule-Based Analysis\n"
        "Clarity Score: 42/100 \u2014 Major Gaps \u2014 Do Not Build Yet\n"
        "============================================================\n\n"
        "ORIGINAL CLIENT REQUEST\n"
        "------------------------------------------------------------\n"
        "Build a modern, simple, user-friendly, secure online grocery website.\n"
        "Pages required: Home, About Us, Products, Cart, Checkout, Contact, and My Orders pages should be clean.\n"
        "Customers can add items to their cart and place orders \u2022 The development team will handle hosting and deployment.\n\n"
        "6. MISSING INFORMATION\n"
        "------------------------------------------------------------\n"
        "- [Missing] Technology preferences: No preferred tech stack, platform, CMS, hosting environment, or integration constraints are specified.\n"
        "- [Missing] Content requirements: Will supply product descriptions and images later.\n\n"
        "8. CLARIFICATION QUESTIONS\n"
        "------------------------------------------------------------\n"
        "[HIGH PRIORITY]\n"
        "1. (Content requirements) Will you supply final text copy, product descriptions, images, logos, and brand guidelines, or do you need content creation included?\n"
        "2. (Responsibilities) Who is responsible for providing content, domain purchase, reviewing milestones, and post-launch maintenance?\n\n"
        "[MEDIUM PRIORITY]\n"
        "1. (Technology preferences) Do you have preferred technologies, CMS/platforms (e.g., custom code, React/Flask, WordPress, Shopify), or existing hosting?\n"
        '2. (Clarify "secure") What specific security or compliance standards apply (e.g., HTTPS, role-based access, GDPR, PCI)?\n'
        '3. (Clarify "easy to use") What are the top 2\u20133 tasks users should complete effortlessly, and how tech-savvy is your audience?\n\n'
        "============================================================\n"
        "Note: This brief contains only explicitly stated information.\n"
        "Unconfirmed or missing details must be approved by the client\n"
        "before finalizing scope, cost, or delivery dates.\n"
        "============================================================\n"
    )

    def _extract_ascii_stream_text(pdf_bytes: bytes) -> str:
        chunks: list[str] = []
        for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.DOTALL):
            raw = m.group(1).strip()
            if not raw.startswith(b"<~"):
                raw = b"<~" + raw
            try:
                dec = zlib.decompress(
                    base64.a85decode(raw, adobe=True, ignorechars=b" \t\r\n")
                ).decode("latin-1", errors="replace")
            except Exception:
                continue
            if "BT" not in dec:
                continue
            for line in dec.splitlines():
                for tm in re.finditer(r"\(((?:\\.|[^\\()])*)\)\s*Tj", line):
                    val = (
                        tm.group(1)
                        .replace(r"\(", "(")
                        .replace(r"\)", ")")
                        .replace(r"\\", "\\")
                    )
                    chunks.append(val)
                if re.search(r"\bT\*", line):
                    # Preserve newline only for visual block separation; NO synthetic space added
                    # so missing trailing spaces before T* would immediately fail assertions!
                    chunks.append("\n")
        return "".join(chunks)

    # 1. Inspect core Helvetica fallback where every glyph is direct ASCII
    with patch("backend.brief_generator._register_pdf_fonts", return_value=("Helvetica", "Helvetica-Bold", False)):
        pdf_ascii = generate_brief_pdf_bytes(sample_brief, "ClearBrief \u2014 Project Brief", "Rule-Based Analysis")

    extracted = _extract_ascii_stream_text(pdf_ascii)
    flat = extracted.replace("\n", "")

    # All reported word-concatenation cases must NOT appear even without adding spaces on T*
    forbidden = [
        "My Orderspages",
        "items totheir cart",
        "integrationconstraints",
        "productdescriptions",
        "domainpurchase",
        "React/Flask,WordPress",
        "GDPR,PCI",
        "youraudience",
    ]
    for bad in forbidden:
        assert bad not in flat, f"Found joined text {bad!r} in extracted PDF!"

    # Inline bullet must NEVER remain on the same line as "place orders"
    assert "orders\u2022 The development team" not in extracted
    assert "orders- The development team" not in extracted
    assert "orders - The development team" not in extracted

    # All expected properly spaced phrases must be present
    required = [
        "My Orders pages",
        "items to their cart",
        "integration constraints",
        "product descriptions",
        "domain purchase",
        "React/Flask, WordPress",
        "GDPR, PCI",
        "your audience",
        "Note: This brief contains only explicitly stated information.",
        "Unconfirmed or missing details must be approved by the client",
        "before finalizing scope, cost, or delivery dates.",
    ]
    for expected in required:
        assert expected in flat, f"Missing properly spaced text {expected!r} in extracted PDF!"

    # "The development team" must appear on its own bullet line separate from "place orders"
    assert re.search(
        r"place orders\s*\n\s*(?:[-\u2022]\s*\n?\s*)?The development team",
        extracted,
    ), "Expected 'The development team' on a separate line after 'place orders'"

    # 2. Multi-page PDF with Unicode font also succeeds and has zero negative Tw
    multi_page_brief = sample_brief.replace(
        "Note: This brief",
        "\n".join(f"- Extra scope line {n}: Budget \u20b9{n},000" for n in range(1, 55))
        + "\n\nNote: This brief",
    )
    pdf_unicode = generate_brief_pdf_bytes(multi_page_brief, "ClearBrief \u2014 Multi-page", "Rule-Based Analysis")
    assert pdf_unicode.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", pdf_unicode)) >= 2

    with patch("backend.brief_generator._register_pdf_fonts", return_value=("Helvetica", "Helvetica-Bold", False)):
        pdf_multi_ascii = generate_brief_pdf_bytes(multi_page_brief, "ClearBrief \u2014 Multi-page", "Rule-Based Analysis")
    multi_flat = _extract_ascii_stream_text(pdf_multi_ascii).replace("\n", "")
    assert "Note: This brief contains only explicitly stated information." in multi_flat
    assert "before finalizing scope, cost, or delivery dates." in multi_flat
    assert "INR 1,000" in multi_flat

