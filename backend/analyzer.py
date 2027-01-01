"""Deterministic, rule-based requirement analyzer for ClearBrief.

Extracts ONLY explicitly stated facts from a client project request,
flags vague/ambiguous language, performs a 9-dimension completeness audit
(Provided / Partially Provided / Missing), removes duplicate features, pages,
and deliverables, calculates a transparent weighted Clarity Score, and
generates domain-aware prioritized clarification questions.
Never invents requirements, budgets, deadlines, audiences, or responsibilities.
"""

from __future__ import annotations

import re
from typing import Any

# Canonical list of the 9 required completeness dimensions.
COVERAGE_DIMENSIONS = (
    "Target audience",
    "Website pages",
    "Required features",
    "Content requirements",
    "Budget",
    "Deadline",
    "Technology preferences",
    "Responsibilities",
    "Definition of done",
)

# Catalog of vague phrases (longest phrases checked first to avoid partial overlap).
VAGUE_PHRASE_RULES: list[dict[str, str]] = [
    {
        "phrase": "all important features",
        "pattern": r"\ball\s+(?:the\s+)?important\s+features?\b",
        "category": "Scope",
        "explanation": "Does not enumerate which specific features are in scope or out of scope.",
        "why_clarification_needed": "Unbounded scope causes missed expectations, underestimated effort, and disputes at delivery.",
        "priority": "High",
        "question": "Which exact features are mandatory for launch, and which can be deferred to a later phase?",
    },
    {
        "phrase": "all necessary features",
        "pattern": r"\ball\s+(?:the\s+)?necessary\s+features?\b",
        "category": "Scope",
        "explanation": "Assumes the developer shares the client's implicit definition of 'necessary'.",
        "why_clarification_needed": "Without an itemized feature list, critical functionality may be omitted or built incorrectly.",
        "priority": "High",
        "question": "Can you list every specific feature you consider necessary for the initial release?",
    },
    {
        "phrase": "all standard features",
        "pattern": r"\ball\s+(?:the\s+)?standard\s+features?\b",
        "category": "Scope",
        "explanation": "'Standard features' varies widely across industries and project types.",
        "why_clarification_needed": "Clear scope requires naming each feature explicitly rather than relying on assumptions.",
        "priority": "High",
        "question": "Which specific features do you expect to be included as standard in this project?",
    },
    {
        "phrase": "everything needed",
        "pattern": r"\beverything\s+needed\b",
        "category": "Scope",
        "explanation": "Leaves deliverables and feature boundaries completely open-ended.",
        "why_clarification_needed": "Cannot estimate time, cost, or acceptance criteria without concrete items.",
        "priority": "High",
        "question": "Could you break down 'everything needed' into a concrete checklist of pages, features, and deliverables?",
    },
    {
        "phrase": "as soon as possible",
        "pattern": r"\bas\s+soon\s+as\s+possible\b",
        "category": "Timeline",
        "explanation": "Expresses urgency without giving an actual calendar date or launch milestone.",
        "why_clarification_needed": "Scheduling, staffing, and scope prioritization require a firm target date.",
        "priority": "High",
        "question": "What exact target date or week do you need the project completed and launched?",
    },
    {
        "phrase": "easy to use",
        "pattern": r"\beasy\s+to\s+use\b",
        "category": "Usability",
        "explanation": "Subjective usability goal with no reference to user skill level or target workflows.",
        "why_clarification_needed": "Usability decisions differ dramatically between technical power users and first-time visitors.",
        "priority": "Medium",
        "question": "What are the top 2–3 tasks users should complete effortlessly, and how tech-savvy is your audience?",
    },
    {
        "phrase": "user-friendly",
        "pattern": r"\buser[\s-]friendly\b",
        "category": "Usability",
        "explanation": "Subjective term that means different things to different stakeholders.",
        "why_clarification_needed": "Needs concrete UX expectations (e.g., mobile navigation, accessibility, step count) to verify.",
        "priority": "Medium",
        "question": "What specific usability goals or accessibility standards define 'user-friendly' for your users?",
    },
    {
        "phrase": "reasonable budget",
        "pattern": r"\breasonable\s+budget\b",
        "category": "Budget",
        "explanation": "Does not state an actual spending limit or budget range.",
        "why_clarification_needed": "Solution architecture and scope recommendations depend directly on budget boundaries.",
        "priority": "High",
        "question": "What is your approximate budget range or maximum spend for this project?",
    },
    {
        "phrase": "high quality",
        "pattern": r"\bhigh[\s-]quality\b",
        "category": "Quality",
        "explanation": "Undefined quality benchmark with no measurable acceptance standards.",
        "why_clarification_needed": "Quality must be tied to testable criteria (performance, design review, browser support, testing).",
        "priority": "Medium",
        "question": "What measurable standards (e.g., design benchmarks, test coverage, uptime, accessibility) define high quality for you?",
    },
    {
        "phrase": "best practices",
        "pattern": r"\bbest\s+practices\b",
        "category": "Technical",
        "explanation": "Broad phrase that does not specify which coding, SEO, or security standards apply.",
        "why_clarification_needed": "Aligning on exact standards prevents disagreements during code review or handover.",
        "priority": "Low",
        "question": "Are there specific coding, SEO, security, or accessibility standards you require us to follow?",
    },
    {
        "phrase": "few pages",
        "pattern": r"\b(?:a\s+)?few\s+pages\b",
        "category": "Scope",
        "explanation": "Does not specify the exact number or names of pages to design and build.",
        "why_clarification_needed": "Page count directly impacts design, copywriting, and development estimates.",
        "priority": "High",
        "question": "Which exact pages do you need (for example: Home, About, Services, Pricing, Contact)?",
    },
    {
        "phrase": "several pages",
        "pattern": r"\bseveral\s+pages\b",
        "category": "Scope",
        "explanation": "Unclear page count and page structure.",
        "why_clarification_needed": "Effort scales directly with unique page layouts and content templates.",
        "priority": "High",
        "question": "Can you list the exact pages required and note whether any share the same layout?",
    },
    {
        "phrase": "some features",
        "pattern": r"\bsome\s+features?\b",
        "category": "Scope",
        "explanation": "Refers vaguely to unnamed functionality.",
        "why_clarification_needed": "Developers cannot estimate or build unnamed features.",
        "priority": "High",
        "question": "Which exact features did you have in mind for this build?",
    },
    {
        "phrase": "and more",
        "pattern": r"\band\s+more\b",
        "category": "Scope",
        "explanation": "Open-ended phrase implying unstated additional requirements.",
        "why_clarification_needed": "Open-ended wording creates scope creep if left unclarified before kickoff.",
        "priority": "Low",
        "question": "What specific items are covered by 'and more', if any are required for launch?",
    },
    {
        "phrase": "etc.",
        "pattern": r"\betc\.(?=\s|$|[,;)])|\betc\b",
        "category": "Scope",
        "explanation": "Leaves the list of items incomplete and open to interpretation.",
        "why_clarification_needed": "Every required deliverable or feature should be listed explicitly to prevent omissions.",
        "priority": "Low",
        "question": "Could you replace 'etc.' with the complete list of remaining items you expect in scope?",
    },
    {
        "phrase": "ASAP",
        "pattern": r"\basap\b",
        "category": "Timeline",
        "explanation": "Conveys urgency without stating a concrete deadline or launch date.",
        "why_clarification_needed": "Urgent requests require explicit milestones to confirm feasibility and avoid burnout or delays.",
        "priority": "High",
        "question": "By what exact date do you need this delivered, and is the launch date flexible or fixed?",
    },
    {
        "phrase": "urgently",
        "pattern": r"\burgent(?:ly)?\b",
        "category": "Timeline",
        "explanation": "Signals time pressure without quantifying available days or weeks.",
        "why_clarification_needed": "Realistic scheduling and MVP scoping require a specific target completion date.",
        "priority": "High",
        "question": "What is the hard deadline driving this urgency, and what is the minimum needed to launch by then?",
    },
    {
        "phrase": "quickly",
        "pattern": r"\bquickly\b",
        "category": "Timeline",
        "explanation": "Does not define whether 'quickly' means days, weeks, or a specific target date.",
        "why_clarification_needed": "Mismatched timeline expectations are a primary source of project friction.",
        "priority": "High",
        "question": "What specific timeframe or completion date does 'quickly' mean for you?",
    },
    {
        "phrase": "soon",
        "pattern": r"\bsoon\b",
        "category": "Timeline",
        "explanation": "Relative timing word with no measurable calendar date.",
        "why_clarification_needed": "Milestones cannot be scheduled around an undefined date.",
        "priority": "High",
        "question": "What exact calendar date or timeframe are you targeting for delivery?",
    },
    {
        "phrase": "modern",
        "pattern": r"\bmodern\b",
        "category": "Visual Design",
        "explanation": "Aesthetic preference that varies widely by brand, industry, and taste.",
        "why_clarification_needed": "Without visual references or brand guidelines, design concepts risk missing the mark.",
        "priority": "Medium",
        "question": "Can you share 2–3 reference websites whose 'modern' visual style matches what you want?",
    },
    {
        "phrase": "simple",
        "pattern": r"\bsimple\b",
        "category": "Visual Design / Scope",
        "explanation": "Ambiguous whether 'simple' refers to visual minimalism, fewer features, or ease of use.",
        "why_clarification_needed": "Clarifies whether the goal is reduced visual clutter or intentionally minimal functionality.",
        "priority": "Medium",
        "question": "Does 'simple' mean a minimal visual design, a small feature set, or both?",
    },
    {
        "phrase": "clean",
        "pattern": r"\bclean\b",
        "category": "Visual Design",
        "explanation": "Subjective aesthetic term without defined typography, color, or layout cues.",
        "why_clarification_needed": "Helps translate visual preference into concrete UI guidelines.",
        "priority": "Low",
        "question": "Do you have existing brand colors, fonts, or layout examples that reflect the 'clean' look you want?",
    },
    {
        "phrase": "fast",
        "pattern": r"\bfast\b",
        "category": "Performance",
        "explanation": "Could mean fast page load speed, rapid app response times, or quick development delivery.",
        "why_clarification_needed": "Performance targets and delivery schedules require different technical approaches and measurable thresholds.",
        "priority": "Medium",
        "question": "Does 'fast' refer to page load speed (e.g., under 2 seconds / Lighthouse 90+), or delivery turnaround time?",
    },
    {
        "phrase": "professional",
        "pattern": r"\bprofessional\b",
        "category": "Visual Design",
        "explanation": "Industry-dependent standard that differs for startups, law firms, agencies, or retail.",
        "why_clarification_needed": "Visual tone, imagery, and copywriting style must match the specific audience's expectations.",
        "priority": "Medium",
        "question": "What tone or industry benchmark represents a 'professional' look for your brand (e.g., corporate, minimal, bold)?",
    },
    {
        "phrase": "attractive",
        "pattern": r"\battractive\b",
        "category": "Visual Design",
        "explanation": "Highly subjective aesthetic descriptor with no objective acceptance criteria.",
        "why_clarification_needed": "Reduces design revision cycles by anchoring approval on concrete visual references.",
        "priority": "Medium",
        "question": "Which competitor sites or design styles do you find visually attractive?",
    },
    {
        "phrase": "stunning",
        "pattern": r"\bstunning\b",
        "category": "Visual Design",
        "explanation": "Subjective visual goal without references, photography, or motion expectations.",
        "why_clarification_needed": "Custom visuals, illustrations, and animations significantly affect effort and cost.",
        "priority": "Low",
        "question": "Do you expect custom animations, bespoke illustrations, or brand photography to achieve this look?",
    },
    {
        "phrase": "sleek",
        "pattern": r"\bsleek\b",
        "category": "Visual Design",
        "explanation": "Subjective aesthetic term open to multiple visual interpretations.",
        "why_clarification_needed": "Concrete examples help designers align on layout density, contrast, and polish.",
        "priority": "Low",
        "question": "Could you share a website or app screenshot that exemplifies the 'sleek' style you prefer?",
    },
    {
        "phrase": "intuitive",
        "pattern": r"\bintuitive\b",
        "category": "Usability",
        "explanation": "Depends heavily on user familiarity and domain expectations.",
        "why_clarification_needed": "Needs concrete user journeys or UX criteria to evaluate during testing.",
        "priority": "Medium",
        "question": "Which user flows must feel intuitive on first use, and do you have wireframe or app references?",
    },
    {
        "phrase": "scalable",
        "pattern": r"\bscalable\b",
        "category": "Technical",
        "explanation": "Does not quantify expected users, traffic spikes, or data volume.",
        "why_clarification_needed": "Architecting for 500 users differs greatly in cost from architecting for 500,000 concurrent users.",
        "priority": "Medium",
        "question": "What traffic, user count, or data growth do you expect in the first 6–12 months?",
    },
    {
        "phrase": "secure",
        "pattern": r"\bsecure\b",
        "category": "Technical",
        "explanation": "Does not specify threat model, authentication requirements, or compliance standards.",
        "why_clarification_needed": "Security scope ranges from standard HTTPS/auth to GDPR, HIPAA, PCI-DSS, or penetration testing.",
        "priority": "Medium",
        "question": "What specific security or compliance standards apply (e.g., HTTPS, role-based access, GDPR, PCI)?",
    },
    {
        "phrase": "robust",
        "pattern": r"\brobust\b",
        "category": "Technical",
        "explanation": "Vague reliability or feature-completeness claim without measurable metrics.",
        "why_clarification_needed": "Clarifies expectations for uptime, error handling, backups, and testing.",
        "priority": "Low",
        "question": "What uptime, backup, or error-recovery expectations define a 'robust' system for you?",
    },
    {
        "phrase": "seamless",
        "pattern": r"\bseamless\b",
        "category": "Usability / Integration",
        "explanation": "Does not clarify which transitions or third-party integrations must behave seamlessly.",
        "why_clarification_needed": "Hidden integration requirements often introduce unplanned API or data-sync work.",
        "priority": "Medium",
        "question": "Which exact user flows or third-party integrations need to connect seamlessly?",
    },
    {
        "phrase": "affordable",
        "pattern": r"\baffordable\b",
        "category": "Budget",
        "explanation": "Subjective cost term without a dollar/currency range.",
        "why_clarification_needed": "Prevents quoting a solution far above or below what is realistically feasible.",
        "priority": "High",
        "question": "What specific budget range do you consider affordable for this project?",
    },
    {
        "phrase": "cheap",
        "pattern": r"\bcheap\b",
        "category": "Budget",
        "explanation": "Signals budget sensitivity without specifying a concrete cap or scope trade-offs.",
        "why_clarification_needed": "Helps propose appropriate templates, off-the-shelf tools, or phased delivery.",
        "priority": "High",
        "question": "What is your strict budget ceiling, and are you open to using templates or phased delivery to stay within it?",
    },
    {
        "phrase": "flexible",
        "pattern": r"\bflexible\b",
        "category": "Scope / Timeline",
        "explanation": "Unclear whether budget, timeline, scope, or architecture is meant to be flexible.",
        "why_clarification_needed": "Defines which project constraints are fixed versus negotiable.",
        "priority": "Low",
        "question": "Which parts of the project are flexible (timeline, scope, budget, or future feature additions)?",
    },
    {
        "phrase": "engaging",
        "pattern": r"\bengaging\b",
        "category": "Visual Design / Content",
        "explanation": "Does not specify whether engagement comes from content, interactivity, or conversion flows.",
        "why_clarification_needed": "Helps prioritize the right UX, interactive elements, or copywriting support.",
        "priority": "Low",
        "question": "What concrete user action indicates engagement (e.g., sign-ups, bookings, time on page, inquiries)?",
    },
    {
        "phrase": "dynamic",
        "pattern": r"\bdynamic\b",
        "category": "Technical",
        "explanation": "Could mean animations, database-driven content, CMS editing, or real-time updates.",
        "why_clarification_needed": "Database-driven or real-time features require substantially more engineering than static pages.",
        "priority": "Medium",
        "question": "Does 'dynamic' mean animated UI, content you can edit via a CMS, or real-time data updates?",
    },
    {
        "phrase": "cutting-edge",
        "pattern": r"\bcutting[\s-]edge\b",
        "category": "Technical / Design",
        "explanation": "Does not clarify whether modern visuals or specific emerging technologies are expected.",
        "why_clarification_needed": "Prevents over-engineering with unnecessary experimental tech.",
        "priority": "Low",
        "question": "Are you asking for a contemporary visual design, or specific newer technologies/AI capabilities?",
    },
    {
        "phrase": "world-class",
        "pattern": r"\bworld[\s-]class\b",
        "category": "Quality",
        "explanation": "Aspirational label with no concrete benchmark or acceptance criteria.",
        "why_clarification_needed": "Aligns expectations between ambition, scope, budget, and timeline.",
        "priority": "Low",
        "question": "Which specific reference products represent the quality benchmark you want to match?",
    },
]

# Explicit feature detection patterns: (pattern, canonical label)
# Specific domain features are listed BEFORE generic equivalents so deduplication
# keeps the precise, individual feature requested by the client.
FEATURE_PATTERNS: list[tuple[str, str]] = [
    # --- Clinic / Healthcare booking portal individual features ---
    (r"\b(?:patient(?:s)?\s+(?:registration|register|sign[\s-]?up|account\s+creation)|(?:register|sign\s*up)\s+(?:as\s+)?(?:a\s+)?patient(?:s)?|patients?\s+(?:can|should\s+be\s+able\s+to|to)\s+register)\b", "Patient registration"),
    (r"\b(?:patient(?:s)?\s+(?:log[\s-]?in|sign[\s-]?in|portal\s+login)|patients?\s+(?:can|should\s+be\s+able\s+to|to)\s+(?:register,\s*)?log\s*in)\b", "Patient login"),
    (r"\b(?:doctor(?:s|'s)?\s+(?:listing|list|directory|browse)|browse\s+doctors?|view\s+doctors?|find\s+(?:a\s+)?doctor)\b", "Doctor listing"),
    (r"\b(?:doctor(?:s|'s)?\s+speciali[sz]ations?|speciali[sz]ations?|specialt(?:y|ies)\s+(?:filter|listing|search)|by\s+specialty)\b", "Doctor specialization"),
    (r"\b(?:appointment\s+cancellation|cancel\s+(?:an\s+|their\s+)?appointments?|reschedule\s+(?:or\s+cancel\s+)?appointments?)\b", "Appointment cancellation"),
    (r"\b(?:appointment\s+history|past\s+appointments?|view\s+(?:past\s+)?appointments?|booking\s+history)\b", "Appointment history"),
    (r"\b(?:doctor\s+profile\s+management|manage\s+doctor(?:s|'s)?\s+profiles?|add(?:/edit)?\s+doctor\s+profiles?|edit\s+doctor\s+profiles?)\b", "Doctor profile management"),
    (r"\b(?:appointment\s+schedule\s+management|manage\s+(?:appointment\s+)?schedules?|manage\s+(?:doctor\s+)?availability|slot\s+management|time\s+slot\s+management)\b", "Appointment schedule management"),
    (r"\b(?:patient\s+booking\s+management|manage\s+patient\s+bookings?|manage\s+(?:patient\s+)?appointments?)\b", "Patient booking management"),
    (r"\b(?:appointment\s+booking|book(?:ing)?\s+(?:an\s+|online\s+)?appointments?|online\s+appointment(?:s)?|schedule\s+(?:an\s+)?appointments?)\b", "Appointment booking"),

    # --- E-Commerce website individual features ---
    (r"\b(?:customer(?:s)?\s+(?:registration|register|sign[\s-]?up)|(?:register|sign\s*up)\s+(?:as\s+)?(?:a\s+)?customer(?:s)?|customers?\s+(?:can|should\s+be\s+able\s+to|to)\s+register)\b", "Customer registration"),
    (r"\b(?:customer(?:s)?\s+(?:registration\s+and\s+)?(?:log[\s-]?in|sign[\s-]?in)|customers?\s+(?:can|should\s+be\s+able\s+to|to)\s+(?:register,\s*)?log\s*in)\b", "Customer login"),
    (r"\b(?:admin(?:istrator)?\s+(?:log[\s-]?in|sign[\s-]?in|authentication))\b", "Admin login"),
    (r"\b(?:product\s+catalog(?:ue)?|browse\s+(?:[a-z]+\s+)?products?|product\s+listing(?:s)?|view\s+(?:[a-z]+\s+)?products?)\b", "Product catalog"),
    (r"\b(?:product\s+search|search\s+(?:and\s+filter\s+)?(?:[a-z]+\s+)?products?|search\s+by\s+(?:product|name|keyword))\b", "Product search"),
    (r"\b(?:category\s+filter(?:ing|s)?|filter(?:ing)?\s+by\s+category|browse\s+by\s+category|product\s+categories?)\b", "Category filtering"),
    (r"\b(?:filter(?:ing)?\s+(?:[a-z]+\s+)?products?|product\s+filter(?:ing|s)?)\b", "Product filtering"),
    (r"\b(?:add,?\s*edit\s*(?:,?\s*and\s+|\s*/\s*)delete\s+products?|manage\s+(?:[a-z]+\s+)?products?|product\s+management|crud\s+(?:for\s+)?products?)\b", "Product management (add, edit, delete)"),
    (r"\b(?:update\s+prices?|price\s+management|manage\s+prices?|edit\s+prices?)\b", "Price management"),
    (r"\b(?:monitor\s+inventory|inventory\s+(?:management|monitoring|tracking)|stock\s+tracking)\b", "Inventory management"),
    (r"\b(?:manage\s+(?:customer\s+)?orders?|order\s+management)\b", "Order management"),
    (r"\b(?:shopping\s+cart|add\s+(?:products?\s+)?to\s+cart|cart(?:\s+page|\s+functionality)?)\b", "Shopping cart"),
    (r"\b(?:checkout(?:\s+flow|\s+process|\s+page)?|place\s+orders?)\b", "Checkout"),
    (r"\b(?:cash\s+on\s+delivery|\bcod\b)\b", "Cash on Delivery"),
    (r"\b(?:online\s+payment(?:s)?|payment\s+gateway|stripe|paypal|razorpay|credit\s+card\s+payment(?:s)?|upi\s+payment(?:s)?|debit\s+card)\b", "Online payment"),
    (r"\b(?:order\s+history|past\s+orders?|view\s+(?:past\s+)?orders?)\b", "Order history"),
    (r"\b(?:order\s+tracking|track\s+(?:my\s+|their\s+)?orders?)\b", "Order tracking"),

    # --- Cross-domain / general features ---
    (r"\b(?:email\s+notifications?|email\s+alerts?|email\s+confirmation(?:s)?|appointment\s+reminders?\s+(?:via|by)\s+email)\b", "Email notifications"),
    (r"\b(?:sms\s+notifications?|sms\s+alerts?|push\s+notifications?|notifications?)\b", "Notifications / alerts"),
    (r"\b(?:user\s+authentication|authentication|auth|log\s*in|sign[\s-]?in|sign[\s-]?up|registration|register\s+accounts?|oauth|sso)\b", "User authentication"),
    (r"\b(?:admin\s+(?:panel|dashboard|portal|interface)|back[\s-]?office)\b", "Admin dashboard"),
    (r"\b(?:role[\s-]based\s+access|rbac|user\s+roles?|permissions?)\b", "Role-based access control"),
    (r"\b(?:contact\s+form|inquiry\s+form|lead\s+form)\b", "Contact / inquiry form"),
    (r"\b(?:payment(?:s)?|billing|subscriptions?)\b", "Payment integration"),
    (r"\b(?:e[\s-]?commerce|online\s+store)\b", "E-commerce storefront"),
    (r"\b(?:analytics|reporting|reports?|metrics\s+dashboard|charts?)\b", "Analytics / reporting"),
    (r"\b(?:search\s+(?:bar|feature|function(?:ality)?)|filtering|filters?|sorting)\b", "Search & filtering"),
    (r"\b(?:booking|reservations?|appointments?|scheduling|calendar\s+integration)\b", "Booking / scheduling system"),
    (r"\b(?:blog|articles?|news\s+section|cms|content\s+management)\b", "Blog / CMS content management"),
    (r"\b(?:live\s+chat|chat\s+widget|messaging|chatbot)\b", "Chat / messaging"),
    (r"\b(?:multi[\s-]?language|multilingual|i18n|localization|translation)\b", "Multi-language support"),
    (r"\b(?:mobile[\s-]responsive|responsive\s+(?:design|layout|on\s+mobile(?:,\s*tablet(?:\s*(?:and|&)\s*desktop)?)?)|mobile[\s-]friendly|mobile[\s-]first)\b", "Mobile-responsive layout"),
    (r"\b(?:user\s+profiles?|account\s+management|member\s+portal)\b", "User profile / account management"),
    (r"\b(?:file\s+uploads?|image\s+uploads?|document\s+uploads?|media\s+library)\b", "File / media upload"),
    (r"\b(?:export\s+(?:to\s+)?(?:pdf|csv|excel|txt)|downloadable\s+reports?|pdf\s+generation)\b", "Report / file export"),
    (r"\b(?:api\s+integration|third[\s-]party\s+integration|webhook|crm\s+integration|rest\s+api)\b", "API / third-party integration"),
    (r"\b(?:newsletter|email\s+signup|mailchimp|mailing\s+list)\b", "Newsletter / email signup"),
    (r"\b(?:maps?|google\s+maps?|store\s+locator|geolocation)\b", "Map / location integration"),
    (r"\b(?:social\s+media\s+(?:links?|integration|feeds?|sharing))\b", "Social media links / integration"),
    (r"\b(?:testimonials?|reviews?|ratings?)\b", "Testimonials / reviews"),
    (r"\b(?:gallery|portfolio\s+grid|showcase|image\s+slider|carousel)\b", "Gallery / portfolio showcase"),
    (r"\b(?:faq|frequently\s+asked\s+questions|help\s+center)\b", "FAQ / help section"),
    (r"\b(?:dark\s+mode|theme\s+toggle|light\s*/\s*dark)\b", "Dark / light theme toggle"),
    (r"\b(?:seo|search\s+engine\s+optimization|meta\s+tags?|sitemap)\b", "SEO setup"),
    (r"\b(?:inventory\s+management|stock\s+tracking|order\s+management)\b", "Order / inventory management"),
    (r"\b(?:invoices?|invoicing|receipts?)\b", "Invoicing / receipts"),
    (r"\b(?:password\s+reset|forgot\s+password|two[\s-]factor|2fa|mfa)\b", "Password reset / 2FA"),
]

# When a specific feature is extracted, suppress overlapping generic parent labels.
FEATURE_SUPPRESSION_MAP: dict[str, set[str]] = {
    "Patient registration": {"User authentication"},
    "Patient login": {"User authentication"},
    "Customer registration": {"User authentication"},
    "Customer login": {"User authentication"},
    "Admin login": {"User authentication"},
    "Appointment booking": {"Booking / scheduling system"},
    "Appointment cancellation": {"Booking / scheduling system"},
    "Appointment history": {"Booking / scheduling system"},
    "Appointment schedule management": {"Booking / scheduling system"},
    "Patient booking management": {"Booking / scheduling system"},
    "Email notifications": {"Notifications / alerts"},
    "Product catalog": {"E-commerce storefront"},
    "Shopping cart": {"E-commerce storefront"},
    "Product search": {"Search & filtering"},
    "Product filtering": {"Search & filtering"},
    "Category filtering": {"Search & filtering"},
    "Online payment": {"Payment integration"},
    "Cash on Delivery": {"Payment integration"},
    "Order tracking": {"Order / inventory management"},
    "Order management": {"Order / inventory management"},
    "Inventory management": {"Order / inventory management"},
}

# Explicit deliverable patterns: (pattern, canonical label)
# Ordered from more specific to more general to prevent duplicates like
# "Admin dashboard" + "Dashboard".
DELIVERABLE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(?:landing\s+page)\b", "Landing page"),
    (r"\b(?:web\s*app(?:lication)?|web\s+portal|booking\s+portal|patient\s+portal|online\s+portal)\b", "Web application"),
    (r"\b(?:e[\s-]?commerce\s+(?:website|site|platform|store)|online\s+store)\b", "E-commerce website"),
    (r"\b(?:website|web\s+site)\b", "Website"),
    (r"\b(?:mobile\s+app(?:lication)?|ios\s+app|android\s+app)\b", "Mobile application"),
    (r"\b(?:admin\s+(?:panel|dashboard|portal))\b", "Admin dashboard"),
    (r"\b(?:dashboard)\b", "Dashboard"),
    (r"\b(?:rest\s+api|backend\s+api|api\s+endpoints?)\b", "REST API / backend service"),
    (r"\b(?:database(?:\s+schema)?)\b", "Database setup / schema"),
    (r"\b(?:wireframes?|mockups?|prototypes?|figma\s+designs?|ui/ux\s+designs?)\b", "UI/UX designs / wireframes / mockups"),
    (r"\b(?:source\s+code|codebase|github\s+repo(?:sitory)?)\b", "Source code / repository"),
    (r"\b(?:deployment|deploy\s+(?:to|on)|hosting\s+setup|live\s+launch)\b", "Production deployment"),
    (r"\b(?:documentation|user\s+guide|handover\s+docs?|training\s+guide)\b", "Documentation / handover guide"),
    (r"\b(?:test\s+suite|automated\s+tests?|qa\s+testing|unit\s+tests?)\b", "Test suite / QA verification"),
    (r"\b(?:logo|brand(?:ing)?\s+guidelines?|visual\s+identity)\b", "Logo / branding assets"),
]

# Deliverable suppression map so generic items are never duplicated beside specific ones.
DELIVERABLE_SUPPRESSION_MAP: dict[str, set[str]] = {
    "Admin dashboard": {"Dashboard"},
    "E-commerce website": {"Website"},
    "Web application": {"Website"},
}

# Explicit technology terms for constraint extraction & coverage check.
TECH_PATTERNS = [
    r"\breact(?:\.js|js)?\b",
    r"\bnext\.?js\b",
    r"\bvue(?:\.js|js)?\b",
    r"\bangular\b",
    r"\bsvelte\b",
    r"\bhtml5?\b",
    r"\bcss3?\b",
    r"\bjavascript\b",
    r"\btypescript\b",
    r"\btailwind(?:\s*css)?\b",
    r"\bbootstrap\b",
    r"\bpython\b",
    r"\bflask\b",
    r"\bdjango\b",
    r"\bfastapi\b",
    r"\bnode(?:\.js|js)?\b",
    r"\bexpress(?:\.js)?\b",
    r"\bphp\b",
    r"\blaravel\b",
    r"\bwordpress\b",
    r"\bshopify\b",
    r"\bwebflow\b",
    r"\bwix\b",
    r"\bsquarespace\b",
    r"\bpostgresql\b|\bpostgres\b",
    r"\bmysql\b",
    r"\bsqlite\b",
    r"\bmongodb\b",
    r"\bfirebase\b",
    r"\bsupabase\b",
    r"\baws\b",
    r"\bazure\b",
    r"\bgcp\b|\bgoogle\s+cloud\b",
    r"\bdocker\b",
    r"\bvercel\b",
    r"\bnetlify\b",
    r"\bheroku\b",
    r"\bgraphql\b",
    r"\bstripe\b",
    r"\bpaypal\b",
    r"\brazorpay\b",
]

# Canonical page normalization map (avoids duplicates like Service / Services, Home / Homepage)
CANONICAL_PAGE_MAP: list[tuple[str, str]] = [
    (r"\b(?:home\s*page|home)\b", "Home"),
    (r"\b(?:about\s+us|about)\b", "About"),
    (r"\b(?:services?|our\s+services)\b", "Services"),
    (r"\b(?:pricing|plans?)\b", "Pricing"),
    (r"\b(?:contact\s+us|contact)\b", "Contact"),
    (r"\b(?:doctors?|our\s+doctors?)\b", "Doctors"),
    (r"\b(?:departments?|specialt(?:y|ies))\b", "Departments"),
    (r"\b(?:my\s+appointments?|appointment\s+history)\b", "My Appointments"),
    (r"\b(?:book\s+(?:an?\s+)?appointments?|appointment\s+booking)\b", "Book Appointment"),
    (r"\b(?:appointments?|booking)\b", "Booking"),
    (r"\b(?:blog|news|articles?)\b", "Blog"),
    (r"\b(?:faq|frequently\s+asked\s+questions)\b", "FAQ"),
    (r"\b(?:portfolio|work)\b", "Portfolio"),
    (r"\b(?:gallery)\b", "Gallery"),
    (r"\b(?:products?|catalog(?:ue)?)\b", "Products"),
    (r"\b(?:shop|store)\b", "Shop"),
    (r"\b(?:cart|shopping\s+cart)\b", "Cart"),
    (r"\b(?:my\s+orders?|order\s+history)\b", "My Orders"),
    (r"\b(?:checkout)\b", "Checkout"),
    (r"\b(?:login|sign[\s-]?in)\b", "Login"),
    (r"\b(?:sign[\s-]?up|register|registration)\b", "Sign Up"),
    (r"\b(?:dashboard)\b", "Dashboard"),
    (r"\b(?:privacy\s+policy)\b", "Privacy Policy"),
    (r"\b(?:terms(?:\s+of\s+service|\s+and\s+conditions)?)\b", "Terms"),
    (r"\b(?:careers?)\b", "Careers"),
    (r"\b(?:testimonials?|reviews?)\b", "Testimonials"),
    (r"\b(?:menu)\b", "Menu"),
    (r"\b(?:case\s+studies)\b", "Case Studies"),
]

# Explicit page context clauses (so "service information" or "contact form" aren't misread as pages)
PAGE_LIST_CLAUSE_PATTERN = re.compile(
    r"(?:required\s+pages?|website\s+pages?|web\s+pages?|pages?\s+(?:needed|required|include(?:s|d)?)|"
    r"pages?\s*:|include\s+(?:the\s+)?(?:following\s+)?pages?\s*:?)\s*([^.\n;]+)",
    re.IGNORECASE,
)
PAGE_SECTION_HEADER_PATTERN = re.compile(
    r"^\s*(?:[-*•]+\s*)?(?:required\s+pages?|website\s+pages?|web\s+pages?|pages?\s+(?:required|needed|to\s+include)|pages?)\s*:\s*$",
    re.IGNORECASE,
)
INLINE_PAGES_PATTERN = re.compile(
    r"\b([A-Za-z][A-Za-z\s,&/]{2,90})\s+pages?\b",
    re.IGNORECASE,
)

# Budget pattern (currency figures or explicit budget phrasing)
BUDGET_VALUE_PATTERN = (
    r"(?:"
    r"budget\s*(?:is|of|:|around|up\s+to|under|max(?:imum)?)\s*(?:about|approx(?:imately)?\s*)?"
    r"(?:\u20b9|\u20ac|\u00a3|\$|Rs\.?|INR|USD|EUR|GBP)?\s*\d[\d,]*(?:\.\d{1,2})?"
    r"(?:\s*(?:[kKmM]|USD|INR|EUR|GBP|dollars?|rupees?|euros?|pounds?|lakhs?|lacs?))?|"
    r"(?:\u20b9|\u20ac|\u00a3|\$|Rs\.?|INR|USD|EUR|GBP)\s*\d[\d,]*(?:\.\d{1,2})?(?:\s*[kKmM]|\s*(?:lakhs?|lacs?))?|"
    r"\d[\d,]*(?:\.\d{1,2})?\s*(?:USD|INR|EUR|GBP|dollars?|rupees?|euros?|pounds?|lakhs?|lacs?)"
    r")"
)

VAGUE_BUDGET_PATTERN = r"\b(?:reasonable\s+budget|low\s+budget|limited\s+budget|affordable|cheap|cost[\s-]effective|budget[\s-]friendly|small\s+budget|tight\s+budget)\b"

# Concrete deadline patterns vs vague timing patterns
CONCRETE_DEADLINE_PATTERN = (
    r"\b(?:"
    r"(?:by|before|deadline(?:\s+is)?|due(?:\s+(?:on|by))?|launch(?:ing)?(?:\s+on|\s+by)?|deliver(?:ed|y)?\s+by|complete(?:d)?\s+by|finish(?:ed)?\s+by)(?:\s*[:\-\u2013\u2014]\s*|\s+)"
    r"(?:\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|\d{4}-\d{2}-\d{2}|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|"
    r"(?:next\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"end\s+of\s+(?:the\s+)?(?:week|month|quarter|year|q[1-4])|"
    r"next\s+(?:week|month|quarter|year))|"
    r"(?:within|in)\s+\d+\s+(?:days?|weeks?|months?|business\s+days?)|"
    r"\b\d{1,2}\s+(?:days?|weeks?|months?)\s+(?:timeline|deadline|turnaround)\b|"
    r"\b(?:q[1-4]\s+\d{4})\b"
    r")\b"
)

VAGUE_DEADLINE_PATTERN = r"\b(?:asap|as\s+soon\s+as\s+possible|quickly|urgently|urgent|soon|right\s+away|fast\s+turnaround)\b"

_AUDIENCE_NOUNS = (
    r"(?:businesses?|startups?|students?|customers?|patients?|freelancers?|teams?|"
    r"enterprises?|consumers?|b2b|b2c|beginners?|seniors?|parents?|teachers?|"
    r"doctors?|clinics?|hospitals?|clients?|shoppers?|travelers?|restaurants?|"
    r"agencies?|developers?|photographers?|enthusiasts?|agents?|job\s+seekers?|"
    r"runners?|athletes?|gamers?|musicians?|artists?|designers?|buyers?|sellers?|"
    r"members?|families|professionals?|founders?|entrepreneurs?|creators?|"
    r"educators?|learners?|owners?|lawyers?|accountants?|consultants?|readers?|"
    r"volunteers?|donors?|visitors?|users?|employees?|staff|admins?|merchants?)"
)

# Explicit target audience patterns
AUDIENCE_PATTERN = (
    r"\b(?:target\s+audience(?:\s+is|\s*:)?\s*[^.;\n]{2,60}|"
    r"audience\s+is\s*[^.;\n]{2,60}|"
    r"(?:aimed\s+at|designed\s+for|built\s+for|targeted\s+at)\s+[^.;\n]{2,60}|"
    r"for\s+(?:(?:a|an|the|our)\s+)?(?:(?:young|local|busy|small|medium|large|new|college|"
    r"university|remote|independent|online|global|enterprise|dental|medical|fitness|"
    r"first[\s-]time|pet|home|business|prospective|multi[\s-]specialty|b2b|b2c)\s+){0,2}"
    + _AUDIENCE_NOUNS
    + r")\b"
)

# Subject-role audience pattern: "Patients should be able to register", "Customers can browse"
AUDIENCE_SUBJECT_ROLE_PATTERN = (
    r"\b(patients?|customers?|shoppers?|students?|doctors?|teachers?|parents?|seniors?|"
    r"beginners?|freelancers?|travelers?|buyers?|sellers?|members?|employees?|learners?|"
    r"donors?|volunteers?|readers?|visitors?|subscribers?|applicants?|tenants?|guests?)\s+"
    r"(?:should\s+be\s+able\s+to|will\s+be\s+able\s+to|must\s+be\s+able\s+to|"
    r"can|need(?:s)?\s+to|should|will|may)\b"
)

# Content asset terms & ownership patterns
CONTENT_ASSET_PATTERN = (
    r"\b(?:doctor\s+photos?|doctor\s+bios?|doctor\s+profiles?|staff\s+profiles?|team\s+profiles?|"
    r"profiles?|service\s+information|service\s+descriptions?|clinic\s+info(?:rmation)?|"
    r"product\s+photos?|product\s+images?|product\s+descriptions?|product\s+data|"
    r"branding\s+assets?|brand\s+assets?|brand\s+guidelines?|brand\s+colors?|brand\s+kit|"
    r"copywriting|text\s+copy|website\s+copy|written\s+content|descriptions?|copy|images?|photos?|"
    r"photography|videos?|logos?|icons?|illustrations?|content|bios?|testimonials?\s+text|"
    r"faqs?\s+content|menu\s+items?|pricing\s+list)\b"
)

CONTENT_VERB_CONTEXT_PATTERN = (
    r"\b(?:provide|supply|share|send|deliver|upload|prepare|write|create|have|furnish)\s+"
    r"(?:(?:the|our|all|final|existing|clinic|company|product|brand|required)\s+){0,2}"
    r"([^.;\n]{2,120})"
)

CONTENT_STANDALONE_PATTERN = (
    r"\b(?:content\s+(?:will\s+be|is|provided|ready|includes?)|"
    r"copywriting|stock\s+photos?|branding\s+assets?|brand\s+assets?|brand\s+guidelines?|"
    r"product\s+photos?|product\s+images?|product\s+descriptions?|"
    r"doctor\s+photos?|doctor\s+bios?|doctor\s+profiles?|"
    r"service\s+information|service\s+descriptions?|need\s+copywriting|write\s+the\s+content|"
    r"(?:images?|photos?|videos?|logos?|copy|content|descriptions?)\s+(?:are|is)\s+(?:ready|available|provided))\b"
)

# Responsibility actors & verbs (never assumes ownership when not mentioned)
_RESP_ACTORS = (
    r"(?:(?:the|our|my|your)\s+)?(?:client|clinic|hospital|company|organization|organisation|"
    r"store|shop|merchant|business|owner|development\s+team|dev\s+team|design\s+team|"
    r"engineering\s+team|marketing\s+team|team|developer|developers|freelancer|agency|contractor|"
    r"vendor|staff|stakeholders?)|we|i|you"
)
_RESP_VERBS_BASE = (
    r"(?:provide|supply|handle|manage|deliver|maintain|host|deploy|write|design|develop|build|review|"
    r"approve|own|test|support|purchase|buy|prepare|share|send|upload|update|configure|"
    r"set\s+up|setup|renew|pay\s+for|take\s+care\s+of|arrange|procure)"
)
_RESP_VERBS_PRESENT = (
    r"(?:provides|supplies|handles|manages|delivers|maintains|hosts|deploys|writes|designs|develops|builds|reviews|"
    r"approves|owns|tests|supports|purchases|buys|prepares|shares|sends|uploads|updates|configures|"
    r"sets\s+up|renews|pays\s+for|takes\s+care\s+of|arranges|procures)"
)

RESPONSIBILITY_PATTERN = (
    r"\b(?:(?:" + _RESP_ACTORS + r")\s+"
    r"(?:(?:will|shall|is\s+going\s+to|are\s+going\s+to|should|to|must)\s+" + _RESP_VERBS_BASE
    + r"|" + _RESP_VERBS_PRESENT + r")\b[^.;\n]{0,110}|"
    r"(?:hosting|domain(?:\s+name)?|maintenance|content|copy|images?|photos?|logos?|"
    r"seo|testing|qa|development|deployment|support|ssl|server|backups?|approvals?|reviews?)\s+"
    r"(?:will\s+be\s+|is\s+|are\s+|should\s+be\s+)?"
    r"(?:handled|managed|provided|supplied|owned|purchased|bought|maintained|configured|"
    r"deployed|written|reviewed|approved|supported)\s+by\s+[^.;\n]{2,60})"
)

# Definition of done / acceptance criteria patterns
DOD_FORMAL_PATTERN = (
    r"\b(?:definition\s+of\s+done|acceptance\s+criteria|sign[\s-]?off|"
    r"success\s+criteria|launch\s+checklist|considered\s+complete|project\s+is\s+done|"
    r"qa\s+sign[\s-]?off|uat|user\s+acceptance\s+testing|lighthouse\s+score\s*(?:>=|>|of)?\s*\d+|"
    r"load\s+(?:in\s+)?under\s+\d+\s*(?:s|sec|seconds|ms)|wcag\s+\d\.\d|all\s+tests?\s+pass(?:ing)?)\b"
)
DOD_PARTIAL_PATTERN = (
    r"\b(?:qa\s+testing|unit\s+tests?\s+pass|integration\s+tests?\s+pass|manual\s+testing\s+complete|"
    r"client\s+approval|approval\s+conditions?|final\s+approval|approved\s+by\s+(?:the\s+)?client)\b"
)
BROWSER_SUPPORT_PATTERN = re.compile(
    r"\b(?:support(?:s|ing)?\s+(?:chrome|edge|firefox|safari)(?:\s*(?:,|and|&)\s*(?:chrome|edge|firefox|safari))*\s*(?:browsers?)?|"
    r"cross[\s-]browser(?:\s+compatibility|\s+support)?|browser\s+compatibility)\b",
    re.IGNORECASE,
)
DOD_PATTERN = DOD_FORMAL_PATTERN

# Explicit action/requirement sentence triggers
EXPLICIT_REQ_TRIGGERS = re.compile(
    r"\b(?:build|create|develop|design|redesign|implement|integrate|launch|add|"
    r"need(?:s)?\s+(?:a|an|to|the)|want(?:s)?\s+(?:a|an|to|the)|looking\s+for|"
    r"must\s+(?:have|include|support|allow|work|be)|should\s+(?:have|include|support|allow|work)|"
    r"require(?:s|d)?|allow(?:s)?\s+users?\s+to|users?\s+(?:can|should\s+be\s+able\s+to)|"
    r"include(?:s|d)?\s+:?)\b",
    re.IGNORECASE,
)

# Extra constraint triggers
CONSTRAINT_SENTENCE_PATTERN = re.compile(
    r"\b(?:must\s+not|cannot|can't|no\s+third[\s-]party|without\s+using|only\s+use|"
    r"browser\s+support|wcag|gdpr|hipaa|pci[\s-]dss|accessibility|load\s+(?:time|under)|"
    r"under\s+\d+\s*(?:seconds?|sec|ms)|offline|static\s+(?:site|website)|no\s+backend|"
    r"limit(?:ed)?\s+to|maximum\s+of|not\s+exceed)\b",
    re.IGNORECASE,
)

# Default missing-info reasons and questions per canonical dimension
MISSING_DIMENSION_META: dict[str, dict[str, str]] = {
    "Target audience": {
        "reason": "The request does not state who the primary users or customers are.",
        "partial_reason": "The audience is hinted at broadly but lacks detail on user roles, needs, or technical comfort.",
        "priority": "Medium",
        "question": "Who is the primary target audience (demographics, roles, or customer segments) and what problem are they solving here?",
    },
    "Website pages": {
        "reason": "No specific pages, screens, or navigation structure are listed.",
        "partial_reason": "Pages are referenced vaguely without an exact page list or count.",
        "priority": "High",
        "question": "Which exact pages or screens must be included in the project (e.g., Home, About, Services, Pricing, Contact)?",
    },
    "Required features": {
        "reason": "No concrete functional features or user actions are specified.",
        "partial_reason": "Features are mentioned broadly (e.g., 'all important features') without an itemized list.",
        "priority": "High",
        "question": "What exact core features and user workflows are required for launch (MVP) versus nice-to-have later?",
    },
    "Content requirements": {
        "reason": "It is unclear who will supply text copy, images, videos, logos, and brand assets — or if they already exist.",
        "partial_reason": "Content is mentioned briefly, but readiness and ownership of all copy and media assets remain unclear.",
        "priority": "Medium",
        "question": "Will you provide final text copy, images, logos, and brand guidelines, or do you need content creation included?",
    },
    "Budget": {
        "reason": "No budget figure or spending range is stated.",
        "partial_reason": "Budget sensitivity is implied using vague wording without a concrete currency range.",
        "priority": "High",
        "question": "What is your budget range or maximum cap for design, development, and ongoing hosting/tools?",
    },
    "Deadline": {
        "reason": "No delivery deadline, target launch date, or timeframe is provided.",
        "partial_reason": "Urgency is stated (e.g., 'quickly' or 'ASAP'), but no concrete calendar date or milestone schedule is given.",
        "priority": "High",
        "question": "What exact target launch date or milestone deadline are you working toward?",
    },
    "Technology preferences": {
        "reason": "No preferred tech stack, platform, CMS, hosting environment, or integration constraints are specified.",
        "partial_reason": "Some technology details are mentioned, but hosting/CMS/platform preferences may still need confirmation.",
        "priority": "Medium",
        "question": "Do you have preferred technologies, CMS/platforms (e.g., custom code, React/Flask, WordPress, Shopify), or existing hosting?",
    },
    "Responsibilities": {
        "reason": "Ownership of tasks such as content supply, hosting, domain setup, QA review, and post-launch maintenance is not assigned.",
        "partial_reason": "Some responsibilities are noted, but full ownership across content, hosting, approvals, and maintenance needs clarity.",
        "priority": "Medium",
        "question": "Who is responsible for providing content, purchasing domain/hosting, reviewing milestones, and post-launch maintenance?",
    },
    "Definition of done": {
        "reason": "No explicit acceptance criteria or client sign-off conditions are defined.",
        "partial_reason": "Approval or testing cues are mentioned, but formal acceptance criteria and sign-off conditions are still missing.",
        "priority": "High",
        "question": "What acceptance criteria must be met for you to consider the project complete and ready for sign-off?",
    },
}


def _dedupe_preserve(items: list[str]) -> list[str]:
    """Deduplicate strings case-insensitively while preserving original order."""
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        cleaned = " ".join(item.split()).strip(" \t,;:-")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            output.append(cleaned)
    return output


def _split_clauses(text: str) -> list[str]:
    """Split text into sentences and bullet clauses while preserving wording."""
    raw_lines = text.splitlines()
    clauses: list[str] = []
    for line in raw_lines:
        stripped = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s+", "", line).strip()
        if not stripped:
            continue
        parts = re.split(r"(?<=[.!?])\s+|;\s+", stripped)
        for part in parts:
            p = part.strip()
            if p:
                clauses.append(p)
    return clauses


def detect_vague_phrases(text: str) -> list[dict[str, Any]]:
    """Find ambiguous/vague expressions in the original client request."""
    found: list[dict[str, Any]] = []
    matched_spans: list[tuple[int, int]] = []
    seen_keys: set[str] = set()

    for rule in VAGUE_PHRASE_RULES:
        matches = list(re.finditer(rule["pattern"], text, flags=re.IGNORECASE))
        if not matches:
            continue

        # Skip matches completely inside an already-captured longer phrase.
        non_overlapping = []
        for match in matches:
            start, end = match.span()
            if any(s <= start and end <= e for s, e in matched_spans):
                continue
            non_overlapping.append(match)

        if not non_overlapping:
            continue

        first_phrase = non_overlapping[0].group(0).strip()
        key = rule["phrase"].lower()
        if key in seen_keys:
            continue
        seen_keys.add(key)
        for match in non_overlapping:
            matched_spans.append(match.span())

        found.append(
            {
                "phrase": first_phrase,
                "canonical": rule["phrase"],
                "category": rule["category"],
                "explanation": rule["explanation"],
                "why_clarification_needed": rule["why_clarification_needed"],
                "count": len(non_overlapping),
                "priority": rule["priority"],
                "question": rule["question"],
            }
        )

    # Sort High -> Medium -> Low, then by order of first appearance in text.
    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    lower_text = text.lower()
    found.sort(
        key=lambda item: (
            priority_rank.get(item["priority"], 3),
            lower_text.find(item["phrase"].lower()),
        )
    )
    return found


def _detect_domain(text: str) -> str:
    """Detect high-level project domain strictly from explicit keywords."""
    lower = text.lower()
    clinic_hits = len(re.findall(r"\b(?:clinic|hospital|patient|doctor|appointment|medical|dental|healthcare)\b", lower))
    ecom_hits = len(re.findall(r"\b(?:e[\s-]?commerce|online\s+store|shopping\s+cart|product\s+catalog|checkout|cash\s+on\s+delivery|order\s+tracking)\b", lower))
    if clinic_hits >= 2 and clinic_hits >= ecom_hits:
        return "clinic"
    if ecom_hits >= 2:
        return "ecommerce"
    return "general"


def _extract_pages(text: str) -> list[str]:
    """Extract and normalize explicitly requested website pages (separate from deliverables).

    Supports inline, comma-separated (same line or line after header), and multiline lists.
    """
    candidates: list[str] = []

    lines = text.splitlines()
    in_pages_block = False
    for line in lines:
        stripped = line.strip()
        if PAGE_SECTION_HEADER_PATTERN.match(stripped):
            in_pages_block = True
            continue
        if in_pages_block:
            if not stripped:
                in_pages_block = False
                continue
            if re.match(r"^[A-Za-z][A-Za-z\s]{1,40}:\s*$", stripped):
                in_pages_block = False
                continue
            cleaned = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s+", "", stripped).strip()
            candidates.append(cleaned)
            if cleaned.endswith(".") and "," in cleaned:
                in_pages_block = False

    for match in PAGE_LIST_CLAUSE_PATTERN.finditer(text):
        candidates.append(match.group(1))
    for match in INLINE_PAGES_PATTERN.finditer(text):
        candidates.append(match.group(1))

    for match in re.finditer(
        r"\b(homepage|home\s+page|about(?:\s+us)?\s+page|services?\s+page|pricing\s+page|"
        r"contact(?:\s+us)?\s+page|blog\s+page|faq\s+page|portfolio\s+page|gallery\s+page|"
        r"products?\s+page|shop\s+page|cart\s+page|checkout\s+page|my\s+orders?\s+page|"
        r"my\s+appointments?\s+page|book\s+(?:an?\s+)?appointments?\s+page|"
        r"login\s+page|sign\s*up\s+page|booking\s+page|doctors?\s+page|privacy\s+policy|terms\s+of\s+service)\b",
        text,
        flags=re.IGNORECASE,
    ):
        candidates.append(match.group(1))

    found_pages: list[str] = []
    seen: set[str] = set()
    for chunk in candidates:
        matched_spans: list[tuple[int, int]] = []
        hits: list[tuple[int, str]] = []
        for pattern, canonical in CANONICAL_PAGE_MAP:
            for m in re.finditer(pattern, chunk, flags=re.IGNORECASE):
                start, end = m.span()
                if any(s <= start and end <= e for s, e in matched_spans):
                    continue
                if any(not (end <= s or start >= e) for s, e in matched_spans):
                    continue
                matched_spans.append((start, end))
                hits.append((start, canonical))
        hits.sort(key=lambda item: item[0])
        for _, canonical in hits:
            key = canonical.lower()
            if key not in seen:
                seen.add(key)
                found_pages.append(canonical)
    return found_pages


def _extract_audience_mentions(text: str) -> list[str]:
    """Extract explicitly stated target audience groups without guessing or duplicating."""
    raw_mentions: list[str] = []
    seen: set[str] = set()

    for match in re.finditer(AUDIENCE_PATTERN, text, flags=re.IGNORECASE):
        raw = " ".join(match.group(0).split()).strip(" .,;:")
        raw = re.sub(r"^(?:target\s+audience|audience\s+is)\s*:?\s*", "", raw, flags=re.IGNORECASE).strip()
        raw = re.sub(r"^(?:for|aimed\s+at|designed\s+for|built\s+for|targeted\s+at)\s+", "", raw, flags=re.IGNORECASE).strip()
        if not raw:
            continue
        key = raw.lower()
        if key not in seen:
            seen.add(key)
            raw_mentions.append(raw)

    for match in re.finditer(AUDIENCE_SUBJECT_ROLE_PATTERN, text, flags=re.IGNORECASE):
        role = match.group(1).strip().lower()
        if role not in seen:
            seen.add(role)
            raw_mentions.append(role)

    deduped: list[str] = []
    for item in sorted(raw_mentions, key=len, reverse=True):
        low = item.lower()
        if any(low != existing.lower() and low in existing.lower() for existing in deduped):
            continue
        deduped.append(item)
    return _dedupe_preserve(deduped)


def _extract_content_mentions(text: str) -> list[str]:
    """Extract explicitly mentioned content assets (copy, photos, profiles, service info, logos)."""
    assets: list[str] = []
    seen: set[str] = set()

    for match in re.finditer(CONTENT_VERB_CONTEXT_PATTERN, text, flags=re.IGNORECASE):
        clause = match.group(1)
        for asset_match in re.finditer(CONTENT_ASSET_PATTERN, clause, flags=re.IGNORECASE):
            val = " ".join(asset_match.group(0).split()).strip().lower()
            if val not in seen:
                seen.add(val)
                assets.append(val)

    for match in re.finditer(CONTENT_STANDALONE_PATTERN, text, flags=re.IGNORECASE):
        val = " ".join(match.group(0).split()).strip().lower()
        if val not in seen:
            seen.add(val)
            assets.append(val)

    deduped: list[str] = []
    sorted_assets = sorted(assets, key=len, reverse=True)
    for asset in sorted_assets:
        if any(asset != existing and asset in existing for existing in deduped):
            continue
        deduped.append(asset)
    lower_text = text.lower()
    deduped.sort(key=lambda a: lower_text.find(a) if a in lower_text else 999999)
    return deduped


def _normalize_features(raw_features: list[str]) -> list[str]:
    """Remove redundant generic parent features when specific ones are extracted."""
    deduped = _dedupe_preserve(raw_features)
    present = set(deduped)
    suppressed: set[str] = set()
    for feat in present:
        suppressed |= FEATURE_SUPPRESSION_MAP.get(feat, set())
    return [f for f in deduped if f not in suppressed]


def _normalize_deliverables(raw_deliverables: list[str]) -> list[str]:
    """Remove duplicate/generic deliverables when more specific deliverables exist."""
    deduped = _dedupe_preserve(raw_deliverables)
    present = set(deduped)
    suppressed: set[str] = set()
    for item in present:
        suppressed |= DELIVERABLE_SUPPRESSION_MAP.get(item, set())
    return [d for d in deduped if d not in suppressed]


def extract_requirements(text: str) -> dict[str, list[str]]:
    """Extract only explicitly stated requirements from client text."""
    clauses = _split_clauses(text)

    confirmed_requirements: list[str] = []
    requested_features: list[str] = []
    deliverables: list[str] = []
    pages: list[str] = []
    deadlines: list[str] = []
    constraints: list[str] = []
    responsibilities: list[str] = []

    in_feature_section = False
    bullet_features: list[str] = []
    for line in text.splitlines():
        raw = line.strip()
        if re.match(r"^(?:features?|requirements?|must[\s-]haves?|includes?|functionalit(?:y|ies))\s*:\s*$", raw, re.IGNORECASE):
            in_feature_section = True
            continue
        if in_feature_section:
            if re.match(r"^(?:[-*•]+|\d+[.)])\s+", raw):
                item = re.sub(r"^(?:[-*•]+|\d+[.)])\s+", "", raw).strip(" .;")
                if len(item) >= 3:
                    bullet_features.append(item)
                continue
            elif not raw or raw.endswith(":"):
                in_feature_section = False

    for clause in clauses:
        clean_clause = clause.strip().rstrip(".")
        if len(clean_clause) < 5:
            continue
        if re.match(r"^(?:budget|deadline|timeline|tech(?:nology)?|stack|audience|responsibilities?)\s*:", clean_clause, re.IGNORECASE):
            confirmed_requirements.append(clean_clause)
        elif EXPLICIT_REQ_TRIGGERS.search(clean_clause):
            confirmed_requirements.append(clean_clause)

    # Filter bare section headings out of confirmed_requirements
    confirmed_requirements = [
        c for c in confirmed_requirements
        if not re.match(r"^(?:pages?\s+required|required\s+pages?|website\s+pages?|customer\s+features?|admin\s+features?|technical\s+requirements?|project\s+details?)\s*:?$", c.strip(), re.IGNORECASE)
    ]

    for pattern, label in FEATURE_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            requested_features.append(label)

    canonical_lower = {f.lower() for f in requested_features}
    for bf in bullet_features:
        if bf.lower() not in canonical_lower and not any(
            bf.lower() in cl or cl in bf.lower() for cl in canonical_lower
        ):
            requested_features.append(bf)

    requested_features = _normalize_features(requested_features)

    client_provided_logo = re.search(
        r"\b(?:client|customer|company|business|clinic|hospital|organization|organisation|store|shop|merchant|owner|we|our\s+team|my\s+team)\s+"
        r"(?:will\s+)?(?:provide|provides|provided|supply|supplies|share|shares)\s+"
        r"(?:the\s+)?[^.;\n]{0,60}\b(?:logo|branding(?:\s+assets?|\s+guidelines?)?|brand\s+assets?|visual\s+identity)\b|"
        r"\b(?:logo|branding(?:\s+assets?|\s+guidelines?)?|brand\s+assets?|visual\s+identity)\b"
        r"[^.;\n]{0,40}\b(?:provided|supplied|shared)\s+by\s+(?:the\s+)?(?:client|customer|company|business|clinic|hospital|organization|organisation|store|shop|merchant|owner)\b",
        text,
        flags=re.IGNORECASE,
    )

    for pattern, label in DELIVERABLE_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            if label == "Logo / branding assets" and client_provided_logo:
                continue
            deliverables.append(label)

    deliverables = _normalize_deliverables(deliverables)

    pages = _extract_pages(text)

    for match in re.finditer(CONCRETE_DEADLINE_PATTERN, text, flags=re.IGNORECASE):
        raw_deadline = match.group(0).strip()
        # Clean redundant "Deadline:" label so UI & brief display clean dates (e.g. "March 15, 2027").
        clean_deadline = re.sub(r"^(?:deadline|target\s+(?:date|launch))\s*(?:is|[:\-\u2013\u2014])\s*", "", raw_deadline, flags=re.IGNORECASE).strip()
        deadlines.append(clean_deadline or raw_deadline)

    vague_deadline_matches = [m.group(0).strip() for m in re.finditer(VAGUE_DEADLINE_PATTERN, text, flags=re.IGNORECASE)]
    for phrase in _dedupe_preserve(vague_deadline_matches):
        deadlines.append(f'"{phrase}" (exact date not specified)')

    for match in re.finditer(BUDGET_VALUE_PATTERN, text, flags=re.IGNORECASE):
        budget_val = match.group(0).strip()
        budget_val = re.sub(r"^budget\s*(?:is|of|:|around|up\s+to|under|max(?:imum)?)\s*", "", budget_val, flags=re.IGNORECASE).strip()
        constraints.append(f"Budget stated: {budget_val}")

    for match in re.finditer(VAGUE_BUDGET_PATTERN, text, flags=re.IGNORECASE):
        constraints.append(f'Budget constraint (unspecified amount): "{match.group(0).strip()}"')

    tech_found: list[str] = []
    for tech_pattern in TECH_PATTERNS:
        match = re.search(tech_pattern, text, flags=re.IGNORECASE)
        if match:
            tech_found.append(match.group(0).strip())
    tech_found = _dedupe_preserve(tech_found)
    if tech_found:
        constraints.append(f"Technology preference: {', '.join(tech_found)}")

    for clause in clauses:
        if CONSTRAINT_SENTENCE_PATTERN.search(clause) or BROWSER_SUPPORT_PATTERN.search(clause):
            constraints.append(clause.strip().rstrip("."))

    for clause in clauses:
        for match in re.finditer(RESPONSIBILITY_PATTERN, clause, flags=re.IGNORECASE):
            resp = match.group(0).strip().rstrip(".,;")
            resp = re.sub(r"\s+(?:and\s+)?$", "", resp).strip()
            if len(resp) >= 8:
                responsibilities.append(resp[0].upper() + resp[1:])

    return {
        "confirmed_requirements": _dedupe_preserve(confirmed_requirements)[:25],
        "requested_features": requested_features[:30],
        "deliverables": deliverables[:20],
        "pages": pages[:25],
        "deadlines": _dedupe_preserve(deadlines)[:10],
        "constraints": _dedupe_preserve(constraints)[:20],
        "responsibilities": _dedupe_preserve(responsibilities)[:15],
    }


def _classify_responsibility_sides(responsibilities: list[str]) -> tuple[bool, bool]:
    """Return (has_client_side, has_dev_side) from extracted responsibility lines."""
    client_re = re.compile(r"\b(?:client|clinic|hospital|company|organization|organisation|store|shop|merchant|owner|our\s+team|my\s+team|we)\b", re.IGNORECASE)
    dev_re = re.compile(r"\b(?:development\s+team|dev\s+team|design\s+team|engineering\s+team|developer|developers|freelancer|agency|contractor|vendor|you|your\s+team)\b", re.IGNORECASE)
    has_client = any(client_re.search(r) for r in responsibilities)
    has_dev = any(dev_re.search(r) for r in responsibilities)
    return has_client, has_dev


def evaluate_coverage(
    text: str,
    requirements: dict[str, list[str]],
    vague_phrases: list[dict[str, Any]],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Check all 9 required project dimensions with evidence-based statuses.

    Statuses: 'Provided', 'Partially Provided', 'Missing'.
    Returns (coverage_all_9, missing_or_partial_items).
    """
    vague_canonicals = {v.get("canonical", v["phrase"]).lower() for v in vague_phrases}

    audience_mentions = _extract_audience_mentions(text)
    # Use normalized extracted requirements as the single source of truth so
    # coverage results can never contradict requirements.*
    pages = list(requirements["pages"]) if "pages" in requirements else _extract_pages(text)
    has_explicit_page_count = bool(re.search(r"\b\d+\s+pages?\b", text, flags=re.IGNORECASE))
    has_vague_pages = bool(vague_canonicals & {"few pages", "several pages"})

    features = requirements.get("requested_features", [])
    has_vague_features = bool(
        vague_canonicals
        & {
            "all important features",
            "all necessary features",
            "all standard features",
            "everything needed",
            "some features",
        }
    )

    content_assets = _extract_content_mentions(text)
    constraints = requirements.get("constraints", [])
    extracted_budgets = [
        re.sub(r"^Budget\s+stated:\s*", "", c, flags=re.IGNORECASE).strip()
        for c in constraints
        if c.lower().startswith("budget stated:")
    ]
    budget_values = extracted_budgets if extracted_budgets else re.findall(BUDGET_VALUE_PATTERN, text, flags=re.IGNORECASE)
    has_vague_budget = any(
        c.lower().startswith("budget constraint") for c in constraints
    ) or bool(re.search(VAGUE_BUDGET_PATTERN, text, flags=re.IGNORECASE))

    extracted_deadlines = requirements.get("deadlines", [])
    concrete_deadlines = [
        d for d in extracted_deadlines if "(exact date not specified)" not in d.lower()
    ]
    has_vague_deadline = any(
        "(exact date not specified)" in d.lower() for d in extracted_deadlines
    ) or bool(re.search(VAGUE_DEADLINE_PATTERN, text, flags=re.IGNORECASE))

    tech_mentions = []
    for p in TECH_PATTERNS:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m:
            tech_mentions.append(m.group(0).strip())
    tech_mentions = _dedupe_preserve(tech_mentions)

    responsibilities = requirements.get("responsibilities", [])
    has_client_resp, has_dev_resp = _classify_responsibility_sides(responsibilities)

    dod_formal_matches = [m.group(0).strip() for m in re.finditer(DOD_FORMAL_PATTERN, text, flags=re.IGNORECASE)]
    dod_partial_matches = [m.group(0).strip() for m in re.finditer(DOD_PARTIAL_PATTERN, text, flags=re.IGNORECASE)]

    status_and_reason: dict[str, tuple[str, str]] = {}

    if audience_mentions:
        preview = ", ".join(audience_mentions[:3])
        status_and_reason["Target audience"] = (
            "Provided",
            f"Explicitly identified: {preview}.",
        )
    else:
        status_and_reason["Target audience"] = (
            "Missing",
            MISSING_DIMENSION_META["Target audience"]["reason"],
        )

    if len(pages) >= 2 or has_explicit_page_count:
        preview = ", ".join(pages[:12]) if pages else "explicit page count stated"
        if len(pages) > 12:
            preview += f" (+{len(pages) - 12} more)"
        status_and_reason["Website pages"] = (
            "Provided",
            f"Identified {len(pages)} page(s): {preview}." if pages else "Explicit page count stated.",
        )
    elif len(pages) == 1 or has_vague_pages:
        status_and_reason["Website pages"] = (
            "Partially Provided",
            (
                f"Only '{pages[0]}' page was named; remaining pages need confirmation."
                if len(pages) == 1
                else MISSING_DIMENSION_META["Website pages"]["partial_reason"]
            ),
        )
    else:
        status_and_reason["Website pages"] = (
            "Missing",
            MISSING_DIMENSION_META["Website pages"]["reason"],
        )

    if features and not has_vague_features:
        status_and_reason["Required features"] = (
            "Provided",
            f"{len(features)} concrete feature(s) explicitly requested.",
        )
    elif features and has_vague_features:
        status_and_reason["Required features"] = (
            "Partially Provided",
            f"{len(features)} feature(s) listed, but vague scope wording (e.g., 'all important features') leaves remaining features open.",
        )
    elif has_vague_features:
        status_and_reason["Required features"] = (
            "Partially Provided",
            MISSING_DIMENSION_META["Required features"]["partial_reason"],
        )
    else:
        status_and_reason["Required features"] = (
            "Missing",
            MISSING_DIMENSION_META["Required features"]["reason"],
        )

    if len(content_assets) >= 2:
        preview = ", ".join(content_assets[:5])
        status_and_reason["Content requirements"] = (
            "Provided",
            f"Client/content assets identified: {preview}.",
        )
    elif len(content_assets) == 1:
        status_and_reason["Content requirements"] = (
            "Partially Provided",
            f"Mentioned '{content_assets[0]}'; confirm whether remaining copy, images, and brand assets are ready.",
        )
    else:
        status_and_reason["Content requirements"] = (
            "Missing",
            MISSING_DIMENSION_META["Content requirements"]["reason"],
        )

    if budget_values:
        val = budget_values[0] if isinstance(budget_values[0], str) else str(budget_values[0])
        val = re.sub(r"^budget\s*(?:is|of|:|around|up\s+to|under|max(?:imum)?)\s*", "", val.strip(), flags=re.IGNORECASE).strip()
        status_and_reason["Budget"] = (
            "Provided",
            f"Budget stated explicitly ({val}).",
        )
    elif has_vague_budget:
        status_and_reason["Budget"] = (
            "Partially Provided",
            MISSING_DIMENSION_META["Budget"]["partial_reason"],
        )
    else:
        status_and_reason["Budget"] = (
            "Missing",
            MISSING_DIMENSION_META["Budget"]["reason"],
        )

    if concrete_deadlines:
        val = concrete_deadlines[0] if isinstance(concrete_deadlines[0], str) else str(concrete_deadlines[0])
        val = re.sub(r"^(?:deadline|target\s+(?:date|launch))\s*(?:is|[:\-\u2013\u2014])\s*", "", val.strip(), flags=re.IGNORECASE).strip()
        status_and_reason["Deadline"] = (
            "Provided",
            f"Target timeframe/date stated ({val}).",
        )
    elif has_vague_deadline:
        status_and_reason["Deadline"] = (
            "Partially Provided",
            MISSING_DIMENSION_META["Deadline"]["partial_reason"],
        )
    else:
        status_and_reason["Deadline"] = (
            "Missing",
            MISSING_DIMENSION_META["Deadline"]["reason"],
        )

    if tech_mentions:
        status_and_reason["Technology preferences"] = (
            "Provided",
            f"Specified technologies: {', '.join(tech_mentions[:6])}.",
        )
    else:
        status_and_reason["Technology preferences"] = (
            "Missing",
            MISSING_DIMENSION_META["Technology preferences"]["reason"],
        )

    ops_resp_re = re.compile(r"\b(?:host(?:ing)?|domain|deploy(?:ment)?|maintain|maintenance|support|ssl|backups?|approv(?:e|al))\b", re.IGNORECASE)
    has_ops_resp = any(ops_resp_re.search(r) for r in responsibilities)

    if ((has_client_resp and has_dev_resp) or len(responsibilities) >= 2) and has_ops_resp:
        status_and_reason["Responsibilities"] = (
            "Provided",
            f"{len(responsibilities)} ownership statement(s) explicitly defined (including operational ownership).",
        )
    elif len(responsibilities) >= 1:
        preview = "; ".join(f'"{r}"' for r in responsibilities[:2])
        status_and_reason["Responsibilities"] = (
            "Partially Provided",
            f"Identified: {preview} — confirm remaining hosting, domain, deployment, approval, and maintenance ownership.",
        )
    else:
        status_and_reason["Responsibilities"] = (
            "Missing",
            MISSING_DIMENSION_META["Responsibilities"]["reason"],
        )

    if dod_formal_matches:
        status_and_reason["Definition of done"] = (
            "Provided",
            f"Acceptance criteria noted ({', '.join(_dedupe_preserve(dod_formal_matches)[:3])}).",
        )
    elif dod_partial_matches:
        cues = ", ".join(_dedupe_preserve(dod_partial_matches)[:4])
        status_and_reason["Definition of done"] = (
            "Partially Provided",
            f"Quality/verification cues stated ({cues}), but formal acceptance criteria and client sign-off conditions are not yet defined.",
        )
    else:
        status_and_reason["Definition of done"] = (
            "Missing",
            MISSING_DIMENSION_META["Definition of done"]["reason"],
        )

    coverage: list[dict[str, str]] = []
    missing_items: list[dict[str, str]] = []

    for dim in COVERAGE_DIMENSIONS:
        status, reason = status_and_reason[dim]
        coverage.append(
            {
                "category": dim,
                "status": status,
                "reason": reason,
            }
        )
        if status != "Provided":
            missing_items.append(
                {
                    "category": dim,
                    "status": status,
                    "reason": reason,
                }
            )

    return coverage, missing_items


DOMAIN_QUESTIONS: dict[str, dict[str, str]] = {
    "clinic": {
        "Website pages": "Which clinic pages are needed (e.g., Home, Doctors, Departments/Specialties, Appointment Booking, Services, Contact)?",
        "Required features": "Which clinic workflows are mandatory for launch (e.g., doctor specialization filter, cancellation/rescheduling, appointment history, email reminders, admin schedule management)?",
        "Content requirements": "Are final doctor bios, clinic service descriptions, and branding assets ready, or should copywriting and image sourcing be included?",
        "Definition of done": "What acceptance criteria (e.g., test appointment bookings, email confirmation delivery, mobile usability, data privacy review) confirm the clinic portal is ready to launch?",
    },
    "ecommerce": {
        "Website pages": "Which store pages are required (e.g., Home, Product Catalog, Product Detail, Cart, Checkout, Order History, About, Contact, Policy pages)?",
        "Required features": "Which store features are mandatory for launch (e.g., category filtering, COD vs online payment gateways, shipping rules, order history, tracking, coupons, returns)?",
        "Content requirements": "Will you supply product photos, pricing, SKUs, and descriptions for the full catalog, or do you need content setup assistance?",
        "Definition of done": "What acceptance criteria (e.g., test orders for online payment/COD, cart/checkout flow QA, performance targets, mobile testing) define completion?",
    },
}

PARTIAL_FOLLOWUP_QUESTIONS: dict[str, str] = {
    "Content requirements": "You already noted some content assets — who will supply the remaining text copy, images, logos, or brand guidelines?",
    "Responsibilities": "Some ownership is already assigned — who will handle the remaining items (hosting, domain purchase, QA approvals, and post-launch maintenance)?",
    "Required features": "Beyond the features already mentioned, are there any other mandatory features required for the first release?",
    "Website pages": "Besides the pages already mentioned, which additional pages or screens should be included in the sitemap?",
    "Definition of done": "Testing, browser, or responsive targets were mentioned — what formal acceptance criteria and client sign-off conditions will mark the project complete?",
}


def generate_clarification_questions(
    missing_items: list[dict[str, str]],
    vague_phrases: list[dict[str, Any]],
    domain: str = "general",
) -> list[dict[str, str]]:
    """Generate prioritized, domain-aware, deduplicated clarification questions.

    Never asks about dimensions that are already marked Provided.
    """
    questions: list[dict[str, str]] = []
    seen_texts: set[str] = set()
    seen_categories: set[str] = set()
    domain_map = DOMAIN_QUESTIONS.get(domain, {})

    for item in missing_items:
        dim = item["category"]
        status = item.get("status", "Missing")
        meta = MISSING_DIMENSION_META.get(dim)
        if not meta:
            continue

        if status == "Partially Provided" and dim in PARTIAL_FOLLOWUP_QUESTIONS:
            q_text = PARTIAL_FOLLOWUP_QUESTIONS[dim]
        else:
            q_text = domain_map.get(dim, meta["question"])

        q_key = re.sub(r"[^a-z0-9]+", " ", q_text.lower()).strip()
        if q_key not in seen_texts:
            seen_texts.add(q_key)
            seen_categories.add(dim.lower())
            questions.append(
                {
                    "priority": meta["priority"],
                    "category": dim,
                    "question": q_text,
                }
            )

    for vague in vague_phrases:
        q_text = vague.get("question", "").strip()
        if not q_text:
            continue
        q_key = re.sub(r"[^a-z0-9]+", " ", q_text.lower()).strip()
        if q_key in seen_texts:
            continue
        canonical = vague.get("canonical", vague["phrase"]).lower()
        if canonical in {"asap", "quickly", "soon", "as soon as possible", "urgently"} and "deadline" in seen_categories:
            continue
        if canonical in {"reasonable budget", "affordable", "cheap"} and "budget" in seen_categories:
            continue
        if canonical in {"all important features", "all necessary features", "all standard features", "some features"} and "required features" in seen_categories:
            continue
        if canonical in {"few pages", "several pages"} and "website pages" in seen_categories:
            continue
        seen_texts.add(q_key)
        questions.append(
            {
                "priority": vague.get("priority", "Medium"),
                "category": f'Clarify "{vague["phrase"]}"',
                "question": q_text,
            }
        )

    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    questions.sort(key=lambda q: priority_rank.get(q["priority"], 3))
    return questions


DIMENSION_WEIGHTS: dict[str, float] = {
    "Required features": 18.0,
    "Budget": 14.0,
    "Deadline": 14.0,
    "Website pages": 12.0,
    "Definition of done": 12.0,
    "Target audience": 10.0,
    "Content requirements": 8.0,
    "Responsibilities": 6.0,
    "Technology preferences": 6.0,
}

CRITICAL_DIMENSIONS = ("Required features", "Budget", "Deadline", "Definition of done")


def compute_clarity_metrics(
    requirements: dict[str, list[str]],
    vague_phrases: list[dict[str, Any]],
    coverage: list[dict[str, str]],
) -> dict[str, Any]:
    """Compute a transparent, weighted Clarity Score (0–100) with plain-English reasons."""
    provided_count = 0
    partial_count = 0
    missing_count = 0
    weighted_earned = 0.0
    total_weight = sum(DIMENSION_WEIGHTS.values())
    critical_missing: list[str] = []

    for item in coverage:
        dim = item["category"]
        status = item["status"]
        weight = DIMENSION_WEIGHTS.get(dim, 10.0)
        if status == "Provided":
            provided_count += 1
            weighted_earned += weight
        elif status in {"Partially Provided", "Needs Clarification"}:
            partial_count += 1
            weighted_earned += weight * 0.55
        else:
            missing_count += 1
            if dim in CRITICAL_DIMENSIONS:
                critical_missing.append(dim)

    base_score = (weighted_earned / max(1.0, total_weight)) * 100.0
    vague_penalty = min(24.0, len(vague_phrases) * 3.0)

    raw_score = base_score - vague_penalty
    score = int(round(max(0.0, min(100.0, raw_score))))

    score_breakdown: list[str] = [
        f"Completeness: {int(round(base_score))}/100 ({provided_count} Provided, {partial_count} Partially Provided, {missing_count} Missing)."
    ]
    if vague_phrases:
        score_breakdown.append(
            f"Ambiguity penalty: -{int(round(vague_penalty))} pts for {len(vague_phrases)} vague phrase(s) requiring measurable criteria."
        )
    else:
        score_breakdown.append("Ambiguity penalty: 0 pts (no common vague phrases detected).")

    if critical_missing:
        score_breakdown.append(
            f"Critical missing items: {', '.join(critical_missing)}."
        )
    else:
        score_breakdown.append("All critical items (features, budget, deadline, definition of done) are at least partially addressed.")

    if score >= 75:
        risk_level = "Low Risk"
        risk_label = "Mostly Clear — Minor Confirmations"
    elif score >= 45:
        risk_level = "Medium Risk"
        risk_label = "Needs Clarification Before Quote"
    else:
        risk_level = "High Risk"
        risk_label = "Major Gaps — Do Not Build Yet"

    return {
        "clarity_score": score,
        "risk_level": risk_level,
        "risk_label": risk_label,
        "dimensions_total": len(coverage),
        "dimensions_provided": provided_count,
        "dimensions_partial": partial_count,
        "dimensions_missing": missing_count,
        "extracted_count": sum(len(v) for v in requirements.values()),
        "vague_count": len(vague_phrases),
        "base_completeness_score": int(round(base_score)),
        "vague_penalty": int(round(vague_penalty)),
        "critical_missing": critical_missing,
        "score_breakdown": score_breakdown,
    }


def analyze_request_rule_based(text: str) -> dict[str, Any]:
    """Run complete deterministic rule-based analysis on a validated request."""
    domain = _detect_domain(text)
    requirements = extract_requirements(text)
    vague_raw = detect_vague_phrases(text)
    coverage, missing_items = evaluate_coverage(text, requirements, vague_raw)
    clarification_questions = generate_clarification_questions(missing_items, vague_raw, domain=domain)

    vague_phrases = [
        {
            "phrase": item["phrase"],
            "category": item["category"],
            "explanation": item["explanation"],
            "why_clarification_needed": item["why_clarification_needed"],
            "count": item["count"],
        }
        for item in vague_raw
    ]

    metrics = compute_clarity_metrics(requirements, vague_phrases, coverage)

    if requirements["deliverables"]:
        deliverable_summary = ", ".join(requirements["deliverables"][:3])
        summary = (
            f"Client request references {deliverable_summary.lower()} "
            f"with {metrics['vague_count']} vague phrase(s) flagged and "
            f"{len(missing_items)} of {metrics['dimensions_total']} key project details missing or partially provided."
        )
    else:
        summary = (
            f"Client request contains {metrics['extracted_count']} explicitly stated item(s), "
            f"{metrics['vague_count']} vague phrase(s) flagged, and "
            f"{len(missing_items)} of {metrics['dimensions_total']} key project details missing or partially provided."
        )

    return {
        "domain": domain,
        "requirements": requirements,
        "vague_phrases": vague_phrases,
        "missing_information": missing_items,
        "coverage": coverage,
        "clarification_questions": clarification_questions,
        "metrics": metrics,
        "summary": summary,
    }
