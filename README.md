# ClearBrief

**AI-Powered Project Requirements Clarification Tool**  
**Team:** NEXGEN MINDS  
**Event:** MeetAndHack Hackathon — Round 2 Submission

---

## Project Overview

**ClearBrief** converts vague, incomplete client project requests into clear, structured, and editable project briefs. It is designed for freelancers, small software development teams, project managers, and web developers who want to prevent scope creep, misunderstandings, and rework before writing a single line of code.

---

## Problem Statement

Clients frequently send ambiguous project requests such as:

> *"Build a modern website quickly with all important features."*

Without structured clarification, teams face:
- Mismatched expectations around design, features, and quality
- Hidden or omitted requirements discovered mid-project
- Unrealistic timelines and budget disputes
- Unnecessary rework and delayed launches

---

## Proposed Solution

ClearBrief inspects any raw client description and:
1. Extracts **only explicitly stated** requirements, features, deliverables, deadlines, constraints, and responsibilities.
2. Detects and highlights **vague or ambiguous language** inline with clear explanations of why each phrase needs clarification.
3. Audits **9 essential project dimensions** to identify missing or partially specified details without inventing anything.
4. Generates **prioritized clarification questions** (`High`, `Medium`, `Low`) ready to copy and send to the client.
5. Builds a **structured, editable project brief** with Copy to Clipboard, Download as TXT, and Reset controls.
6. Supports **optional LLM API integration** with strict JSON schema validation and an automatic, zero-key **rule-based Python fallback** so the application always works reliably.

---

## Core Features

| # | Feature | Description |
|---|---------|-------------|
| 1 | **Project Request Input** | Large textarea with live character counter, sample presets, `Ctrl+Enter` shortcut, clear button, and full empty/invalid/long input validation. |
| 2 | **Context-Aware Requirement Extraction** | Extracts only explicitly stated requirements, individual domain-specific features (clinic booking, e-commerce, general), deliverables, normalized website pages (kept separate from deliverables), deadlines, constraints, and responsibilities (active & passive ownership). |
| 3 | **Vague Language Detection** | Flags ambiguous phrases (`modern`, `simple`, `user-friendly`, `fast`, `professional`, `attractive`, `ASAP`, `all important features`, and 30+ more) with inline highlighting, ambiguity explanation, and impact. |
| 4 | **9-Dimension Completeness Audit** | Evaluates all 9 core dimensions with `Provided`, `Partially Provided`, and `Missing` statuses plus evidence-based explanations for each status. |
| 5 | **Transparent Clarity Score** | Weighted 0–100 rubric across the 9 dimensions minus ambiguity penalty, with plain-English breakdown explaining why the score was assigned. |
| 6 | **Domain-Aware Clarification Questions** | Generates deduplicated client questions prioritized into High, Medium, and Low priority, skipping already-answered dimensions and asking targeted follow-ups for partially provided items. |
| 7 | **Structured Project Brief & Export** | Organizes results into all 8 sections (with separate Website Pages, Budget & Timeline, Responsibilities, Vague Phrases, and Prioritized Questions), supports live editing, Copy to Clipboard, Download TXT, **Download PDF** (matching the latest edited text), and Reset. |
| 8 | **Configurable AI + Fallback** | Reads LLM API settings strictly from environment variables, validates AI JSON output, filters hallucinated vague phrases, handles timeouts/errors, and falls back to rule-based analysis automatically. |

---

## Technology Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (zero build step, responsive SaaS dashboard, XSS-safe DOM rendering)
- **Backend:** Python 3.10+, Flask 3
- **PDF Export:** ReportLab 4+ (`POST /api/export/pdf`)
- **AI Integration:** Configurable HTTP REST integration supporting OpenAI-compatible endpoints and Google Gemini (`requests` + `python-dotenv`)
- **Fallback Engine:** Deterministic Python rule-based NLP/pattern analyzer
- **Testing:** Pytest
- **Version Control:** Git & GitHub

---

## System Architecture

```text
┌──────────────────────────────────────────────────────────┐
│                  Frontend (HTML/CSS/JS)                  │
│  Input & Samples │ Results Dashboard │ Editable Brief    │
└───────────────────────────┬──────────────────────────────┘
                            │ JSON (POST /api/analyze)
┌───────────────────────────▼──────────────────────────────┐
│                    Flask App (app.py)                    │
│    GET /  │  GET /api/health  │  GET /api/sample         │
│    POST /api/analyze  │  Error Handlers (400/404/405/413)│
└───────────────────────────┬──────────────────────────────┘
                            │
        ┌───────────────────┼────────────────────┐
        ▼                   ▼                    ▼
  validators.py       ai_service.py      brief_generator.py
  • Input checks      • Env config       • 8-section brief
  • AI JSON schema    • Timeout/HTTP     • Editable TXT
  • Grounding check     error handling   • Structured view
                            │
                            ▼ (if no key / error / disabled)
                      analyzer.py
                      • Explicit extraction
                      • Vague phrase detection
                      • 9-dimension audit
                      • Prioritized questions
                      • Clarity score (0–100)
```

### Folder Structure

```text
ClearBrief/
├── app.py                     # Flask entry point and API routes
├── requirements.txt           # Python dependencies
├── README.md                  # Documentation
├── .env                       # Local environment variables (gitignored)
├── .env.example               # Template environment variables
├── .gitignore
├── backend/
│   ├── __init__.py
│   ├── validators.py          # Input & AI JSON schema validation
│   ├── analyzer.py            # Rule-based analysis engine
│   ├── ai_service.py          # Configurable LLM integration + fallback
│   └── brief_generator.py     # Structured & editable brief builder
├── frontend/
│   ├── templates/
│   │   └── index.html         # Dashboard template
│   └── static/
│       ├── css/
│       │   └── style.css      # SaaS dashboard styles
│       └── js/
│           └── script.js      # Client logic, validation, exports
├── tests/
│   ├── __init__.py
│   └── test_analyzer.py       # Pytest suite (9+ core scenarios)
└── outputs/                   # Reserved for exported brief artifacts
```

---

## Installation & Setup

### 1. Clone the repository (or open the `ClearBrief` folder)

```bash
cd ClearBrief
```

### 2. Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables (optional)

Copy `.env.example` to `.env` if needed:

```powershell
Copy-Item .env.example .env
```

ClearBrief works **100% without an API key** using the built-in rule-based engine.

| Variable | Default | Description |
|----------|---------|-------------|
| `FLASK_HOST` | `127.0.0.1` | Host interface for Flask |
| `FLASK_PORT` | `5000` | Server port |
| `FLASK_DEBUG` | `false` | Enable Flask debug mode (`true`/`false`) |
| `SECRET_KEY` | *(dev placeholder)* | Flask secret key (set a strong value in production) |
| `AI_PROVIDER` | `openai_compatible` | `openai_compatible`, `gemini`, or `disabled` |
| `AI_API_KEY` | *(empty)* | Optional LLM API key (leave blank for rule-based mode) |
| `AI_API_BASE_URL` | `https://api.openai.com/v1` | Base URL for OpenAI-compatible APIs (e.g., Groq, OpenRouter, Ollama) |
| `AI_MODEL` | `gpt-4o-mini` | Model name to request from the configured provider |
| `AI_TIMEOUT_SECONDS` | `15` | Timeout before falling back to rule-based analysis |
| `MAX_REQUEST_LENGTH` | `10000` | Maximum allowed characters per project request |

> **Security Note:** Never commit `.env` or hardcode API keys in source files. `.env` is excluded by `.gitignore`.

---

## How to Run the Application

```bash
python app.py
```

Then open your browser at:

```text
http://127.0.0.1:5000
```

### Quick Judge Walkthrough (No Setup Needed)
1. Click **Vague Website Request** (or paste your own client request).
2. Click **Analyze Request** (or press `Ctrl + Enter`).
3. Review the **Clarity Score**, **9-dimension Completeness Audit**, **Extracted Requirements**, **Highlighted Vague Language**, **Missing Information**, and **Prioritized Clarification Questions**.
4. Filter questions by priority or click **Copy All**.
5. Edit the **Structured Project Brief**, toggle **Structured Preview**, copy to clipboard, download as `.txt`, or reset to the original generated draft.

---

## API Reference

- `GET /` — Renders the ClearBrief web dashboard.
- `GET /api/health` — Returns service health and non-sensitive AI readiness (`ai_configured` boolean, never exposes keys).
- `GET /api/sample?preset=vague|booking|ecommerce` — Returns curated sample client requests.
- `POST /api/analyze` — Analyzes a project request and returns structured JSON.
- `POST /api/export/pdf` — Converts the latest edited project brief text into a formatted downloadable PDF (`application/pdf`).

Example request:
```json
{
  "project_request": "Build a modern website quickly with all important features.",
  "use_ai": true
}
```

Example error codes:
- `400` — Empty, too short, non-text, or malformed request payload
- `413` — Input exceeds `MAX_REQUEST_LENGTH`
- `415` — Request `Content-Type` is not `application/json`

---

## Running Tests

Run syntax verification and the full Pytest suite:

```bash
python -m py_compile app.py backend/*.py
python -m pytest -v
```

Test coverage includes (**33 automated tests**, verified passing):
1. Vague website request (all key ambiguous expressions detected)
2. Clinic appointment booking portal (all 12 individual clinic features + context detection)
3. E-commerce website (all 11 individual e-commerce features + full audit)
4. Explicit & context-aware target audience detection
5. Client-provided & partial content detection (including descriptions & branding assets)
6. Active, present-tense, and passive responsibility extraction (client vs. dev team; never invented)
7. Budget extraction (`₹1,20,000`, `Rs. 1,20,000`, `INR 120000`, `$8,000`, `Budget of 5000 dollars`, vague budget)
8. Deadline extraction (`Deadline:`, `Due by`, `Launch on`, `Complete within 30 days`, missing deadline)
9. Duplicate deliverable & page normalization/removal (separating deliverables from pages, multiline page lists, excluding client-provided logos from deliverables)
10. Duplicate feature removal (suppressing redundant generic parent labels)
11. Empty and whitespace-only input handling
12. Invalid input types & malformed API payloads (including invalid JSON & wrong Content-Type)
13. Oversized (long) client request handling
14. Missing requirements detection
15. AI explicitly disabled (`use_ai: false`) & AI API unavailable (missing key, timeout, HTTP 503, malformed JSON)
16. Rule-based fallback, AI JSON schema validation & hallucinated phrase filtering
17. Detailed online grocery end-to-end request (7 pages, 16 features, partial DoD, single targeted question)
18. Structured brief generation, PDF export (including Unicode currency symbols `₹`, `€`, `£`, `$`), determinism & Flask routes

## AI Integration & Rule-Based Fallback Details

- **Configuration:** Strictly read from `.env` (`AI_PROVIDER`, `AI_API_KEY`, `AI_API_BASE_URL`, `AI_MODEL`, `AI_TIMEOUT_SECONDS`). Keys are never exposed to frontend code or API responses.
- **Validation:** Every LLM response is checked against ClearBrief's strict JSON schema, and any quoted vague phrase not literally present in the client request is stripped.
- **Fallback:** Whenever `AI_API_KEY` is blank, `AI_PROVIDER=disabled`, or the external LLM times out / returns an HTTP or JSON error, ClearBrief automatically runs the deterministic rule-based engine (`backend/analyzer.py`) and displays an honest banner indicating which engine produced the output.
- **Current Environment Note:** Live external LLM API calls require a valid `AI_API_KEY` in `.env`. Without one, AI integration paths are verified via mocked Pytest tests, while end-to-end execution runs on the deterministic rule-based engine.

---

## Known Limitations

- The rule-based fallback relies on curated English patterns and may miss highly domain-specific jargon or indirect phrasing that an LLM can interpret more flexibly.
- Single-user stateless workflow: briefs are not persisted in a database across browser refreshes (export via **Copy** or **Download TXT**).
- Designed for English client project requests.

---

## Future Roadmap

- Multi-language client request analysis
- PDF & DOCX brief export with custom agency branding
- Saved project history and client share links (with authentication)
- Direct email / Slack / Notion integration for sending clarification questions
- Side-by-side comparison before and after client answers are incorporated
- Estimation ranges derived strictly from confirmed scope items

---

*Built with care by **NEXGEN MINDS** for the MeetAndHack Hackathon Final Round.*
