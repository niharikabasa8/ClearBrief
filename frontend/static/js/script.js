/**
 * ClearBrief Frontend Application
 * Built by Team NEXGEN MINDS — MeetAndHack Hackathon Final Round
 *
 * Uses safe DOM construction (textContent) for all dynamic values to prevent XSS.
 */

(() => {
  "use strict";

  const state = {
    originalBriefText: "",
    lastPayload: null,
    activePriority: "All",
    isAnalyzing: false,
    toastTimer: null,
  };

  // DOM References
  const el = {
    form: document.getElementById("analyzeForm"),
    requestInput: document.getElementById("projectRequestInput"),
    charCounter: document.getElementById("charCounter"),
    validationAlert: document.getElementById("validationAlert"),
    validationMessage: document.getElementById("validationMessage"),
    useAiToggle: document.getElementById("useAiToggle"),
    clearBtn: document.getElementById("clearBtn"),
    analyzeBtn: document.getElementById("analyzeBtn"),
    emptyTrySampleBtn: document.getElementById("emptyTrySampleBtn"),
    sampleButtons: document.querySelectorAll("[data-sample-text]"),

    navResultsLink: document.getElementById("navResultsLink"),
    navBriefLink: document.getElementById("navBriefLink"),

    loadingSection: document.getElementById("loadingSection"),
    emptyStateSection: document.getElementById("emptyStateSection"),
    resultsDashboard: document.getElementById("resultsDashboard"),

    engineModeBadge: document.getElementById("engineModeBadge"),
    engineNoticeText: document.getElementById("engineNoticeText"),

    scoreRingFill: document.getElementById("scoreRingFill"),
    metricClarityScore: document.getElementById("metricClarityScore"),
    metricRiskBadge: document.getElementById("metricRiskBadge"),
    metricRiskDesc: document.getElementById("metricRiskDesc"),
    metricExtracted: document.getElementById("metricExtracted"),
    metricVague: document.getElementById("metricVague"),
    metricQuestions: document.getElementById("metricQuestions"),
    metricQuestionsSub: document.getElementById("metricQuestionsSub"),

    coverageSummaryText: document.getElementById("coverageSummaryText"),
    coverageGrid: document.getElementById("coverageGrid"),
    scoreBreakdownBox: document.getElementById("scoreBreakdownBox"),
    scoreBreakdownList: document.getElementById("scoreBreakdownList"),

    requirementsContainer: document.getElementById("requirementsContainer"),
    highlightedSourceText: document.getElementById("highlightedSourceText"),
    vagueCountBadge: document.getElementById("vagueCountBadge"),
    vagueContainer: document.getElementById("vagueContainer"),
    missingCountBadge: document.getElementById("missingCountBadge"),
    missingContainer: document.getElementById("missingContainer"),

    filterPills: document.querySelectorAll(".filter-pill"),
    questionsContainer: document.getElementById("questionsContainer"),
    copyQuestionsBtn: document.getElementById("copyQuestionsBtn"),

    briefTextarea: document.getElementById("editableBriefTextarea"),
    briefEditedBadge: document.getElementById("briefEditedBadge"),
    briefMetaInfo: document.getElementById("briefMetaInfo"),
    briefStats: document.getElementById("briefStats"),
    copyBriefBtn: document.getElementById("copyBriefBtn"),
    downloadBriefBtn: document.getElementById("downloadBriefBtn"),
    downloadPdfBtn: document.getElementById("downloadPdfBtn"),
    resetBriefBtn: document.getElementById("resetBriefBtn"),

    tabEditBrief: document.getElementById("tabEditBrief"),
    tabPreviewBrief: document.getElementById("tabPreviewBrief"),
    panelEditBrief: document.getElementById("panelEditBrief"),
    panelPreviewBrief: document.getElementById("panelPreviewBrief"),

    toast: document.getElementById("toast"),
  };

  const MAX_LENGTH = Number(el.charCounter?.dataset.max || 10000);
  const RING_CIRCUMFERENCE = 2 * Math.PI * 36;

  // ============================================================
  // Helpers
  // ============================================================
  function createNode(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function showToast(message) {
    if (!el.toast) return;
    el.toast.textContent = message;
    el.toast.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      el.toast.classList.add("hidden");
    }, 2800);
  }

  function showValidationError(message) {
    el.validationMessage.textContent = message;
    el.validationAlert.classList.remove("hidden");
    el.requestInput.classList.add("is-invalid");
    el.requestInput.focus();
  }

  function clearValidationError() {
    el.validationMessage.textContent = "";
    el.validationAlert.classList.add("hidden");
    el.requestInput.classList.remove("is-invalid");
  }

  function updateCharCounter() {
    const len = el.requestInput.value.length;
    el.charCounter.textContent = `${len.toLocaleString()} / ${MAX_LENGTH.toLocaleString()}`;
    el.charCounter.classList.remove("is-near-limit", "is-over-limit");
    if (len > MAX_LENGTH) {
      el.charCounter.classList.add("is-over-limit");
    } else if (len > MAX_LENGTH * 0.9) {
      el.charCounter.classList.add("is-near-limit");
    }
  }

  function updateBriefStats() {
    const text = el.briefTextarea.value;
    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    const lines = text ? text.split("\n").length : 0;
    el.briefStats.textContent = `${words.toLocaleString()} words · ${lines.toLocaleString()} lines`;
    const isEdited = state.originalBriefText !== "" && text !== state.originalBriefText;
    el.briefEditedBadge.classList.toggle("hidden", !isEdited);
  }

  function setLoading(loading) {
    state.isAnalyzing = loading;
    el.analyzeBtn.disabled = loading;
    el.clearBtn.disabled = loading;
    const spinner = el.analyzeBtn.querySelector(".btn-spinner");
    const icon = el.analyzeBtn.querySelector(".btn-icon");
    const label = el.analyzeBtn.querySelector(".btn-label");
    spinner.classList.toggle("hidden", !loading);
    icon.classList.toggle("hidden", loading);
    label.textContent = loading ? "Analyzing…" : "Analyze Request";

    if (loading) {
      el.emptyStateSection.classList.add("hidden");
      el.resultsDashboard.classList.add("hidden");
      el.loadingSection.classList.remove("hidden");
    } else {
      el.loadingSection.classList.add("hidden");
    }
  }

  function enableNavLinks(enabled) {
    [el.navResultsLink, el.navBriefLink].forEach((link) => {
      if (!link) return;
      link.classList.toggle("is-disabled", !enabled);
      link.setAttribute("aria-disabled", String(!enabled));
    });
  }

  async function copyTextToClipboard(text, successMsg) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const helper = document.createElement("textarea");
        helper.value = text;
        helper.style.position = "fixed";
        helper.style.opacity = "0";
        document.body.appendChild(helper);
        helper.select();
        document.execCommand("copy");
        document.body.removeChild(helper);
      }
      showToast(successMsg);
    } catch {
      showToast("Could not access clipboard. Please select and copy manually.");
    }
  }

  // ============================================================
  // Client-Side Pre-Validation (Mirrors Backend Rules)
  // ============================================================
  function validateInputClient(raw) {
    const trimmed = raw.trim();
    if (!trimmed) {
      return "Project request cannot be empty. Paste a client description or click a sample request.";
    }
    if (trimmed.length > MAX_LENGTH) {
      return `Project request is too long (${trimmed.length.toLocaleString()} characters). Maximum allowed is ${MAX_LENGTH.toLocaleString()} characters.`;
    }
    if (!/[A-Za-z0-9]/.test(trimmed)) {
      return "Project request must contain readable text, not only symbols or punctuation.";
    }
    if (trimmed.length < 5) {
      return "Project request is too short. Please provide at least 5 characters describing the project.";
    }
    const words = trimmed.match(/[A-Za-z0-9]+/g) || [];
    if (words.length < 2) {
      return "Please enter at least a couple of words describing what the client wants to build.";
    }
    return null;
  }

  // ============================================================
  // Rendering Functions
  // ============================================================
  function renderEngineBanner(analysis) {
    el.engineModeBadge.classList.remove("is-ai", "is-fallback");
    if (analysis.engine_mode === "ai_assisted") {
      el.engineModeBadge.textContent = "AI-Assisted";
      el.engineModeBadge.classList.add("is-ai");
    } else if (analysis.fallback_reason && analysis.fallback_reason !== "AI API key not configured.") {
      el.engineModeBadge.textContent = "Rule-Based Fallback";
      el.engineModeBadge.classList.add("is-fallback");
    } else {
      el.engineModeBadge.textContent = "Rule-Based Engine";
    }
    el.engineNoticeText.textContent = analysis.notice || "";
  }

  function renderMetrics(analysis) {
    const metrics = analysis.metrics || {};
    const score = Number(metrics.clarity_score || 0);
    const offset = RING_CIRCUMFERENCE * (1 - Math.max(0, Math.min(100, score)) / 100);

    el.metricClarityScore.textContent = String(score);
    el.scoreRingFill.style.strokeDasharray = String(RING_CIRCUMFERENCE);
    requestAnimationFrame(() => {
      el.scoreRingFill.style.strokeDashoffset = String(offset);
    });

    el.metricRiskBadge.className = "risk-pill";
    if (score >= 75) {
      el.scoreRingFill.style.stroke = "#059669";
      el.metricRiskBadge.classList.add("risk-low");
    } else if (score >= 45) {
      el.scoreRingFill.style.stroke = "#d97706";
      el.metricRiskBadge.classList.add("risk-medium");
    } else {
      el.scoreRingFill.style.stroke = "#e11d48";
      el.metricRiskBadge.classList.add("risk-high");
    }
    el.metricRiskBadge.textContent = metrics.risk_level || "Reviewed";
    el.metricRiskDesc.textContent = metrics.risk_label || "";

    el.metricExtracted.textContent = String(metrics.extracted_count ?? 0);
    el.metricVague.textContent = String(metrics.vague_count ?? 0);

    const questions = analysis.clarification_questions || [];
    const high = questions.filter((q) => q.priority === "High").length;
    const med = questions.filter((q) => q.priority === "Medium").length;
    const low = questions.filter((q) => q.priority === "Low").length;
    el.metricQuestions.textContent = String(questions.length);
    el.metricQuestionsSub.textContent = `${high} High · ${med} Med · ${low} Low`;
  }

  function renderCoverage(analysis) {
    const coverage = analysis.coverage || [];
    const provided = coverage.filter((c) => c.status === "Provided").length;
    const partial = coverage.filter((c) => c.status === "Partially Provided" || c.status === "Needs Clarification").length;
    el.coverageSummaryText.textContent = partial > 0
      ? `${provided} provided · ${partial} partial / ${coverage.length}`
      : `${provided} / ${coverage.length} provided`;
    el.coverageGrid.textContent = "";

    coverage.forEach((item) => {
      let cls = "coverage-missing";
      let tag = "Missing";
      if (item.status === "Provided") {
        cls = "coverage-provided";
        tag = "✓ Provided";
      } else if (item.status === "Partially Provided" || item.status === "Needs Clarification") {
        cls = "coverage-partial";
        tag = "⚠ Partially Provided";
      }
      const box = createNode("div", `coverage-item ${cls}`);
      const top = createNode("div", "coverage-item-top");
      top.appendChild(createNode("span", "", item.category));
      top.appendChild(createNode("span", "coverage-tag", tag));
      box.appendChild(top);
      if (item.reason) {
        box.appendChild(createNode("span", "coverage-reason", item.reason));
      }
      el.coverageGrid.appendChild(box);
    });

    const reasons = analysis.metrics?.score_breakdown || [];
    if (el.scoreBreakdownBox && el.scoreBreakdownList) {
      el.scoreBreakdownList.textContent = "";
      if (reasons.length > 0) {
        reasons.forEach((r) => el.scoreBreakdownList.appendChild(createNode("li", "", r)));
        el.scoreBreakdownBox.classList.remove("hidden");
      } else {
        el.scoreBreakdownBox.classList.add("hidden");
      }
    }
  }

  function renderRequirements(requirements) {
    el.requirementsContainer.textContent = "";
    const groups = [
      { key: "confirmed_requirements", title: "Confirmed Requirements", empty: "No explicit requirement statements extracted." },
      { key: "requested_features", title: "Requested Features", empty: "Not explicitly stated — requires confirmation." },
      { key: "deliverables", title: "Deliverables", empty: "No specific deliverables explicitly named." },
      { key: "pages", title: "Website Pages", empty: "No specific website pages explicitly named." },
      { key: "deadlines", title: "Deadlines & Timeline", empty: "No deadline or timeframe stated." },
      { key: "constraints", title: "Constraints (Budget / Tech / Rules)", empty: "No budget, tech, or policy constraints stated." },
      { key: "responsibilities", title: "Responsibilities", empty: "Ownership of content, hosting, and maintenance not stated." },
    ];

    groups.forEach((group) => {
      const items = requirements?.[group.key] || [];
      const card = createNode("div", "req-group");

      const header = createNode("div", "req-group-header");
      header.appendChild(createNode("span", "req-group-title", group.title));
      header.appendChild(createNode("span", "req-group-count", String(items.length)));
      card.appendChild(header);

      if (items.length === 0) {
        card.appendChild(createNode("p", "req-empty", group.empty));
      } else {
        const ul = createNode("ul", "req-list");
        items.forEach((item) => ul.appendChild(createNode("li", "", item)));
        card.appendChild(ul);
      }
      el.requirementsContainer.appendChild(card);
    });
  }

  function renderHighlightedSource(originalText, vaguePhrases) {
    el.highlightedSourceText.textContent = "";
    if (!vaguePhrases || vaguePhrases.length === 0) {
      el.highlightedSourceText.textContent = originalText;
      return;
    }

    // Build non-overlapping match intervals safely (case-insensitive literal matches).
    const lowerText = originalText.toLowerCase();
    const intervals = [];
    vaguePhrases.forEach((item) => {
      const needle = (item.phrase || "").toLowerCase();
      if (!needle) return;
      let startIdx = 0;
      while ((startIdx = lowerText.indexOf(needle, startIdx)) !== -1) {
        intervals.push({
          start: startIdx,
          end: startIdx + needle.length,
          explanation: item.explanation,
          category: item.category,
        });
        startIdx += needle.length;
      }
    });

    intervals.sort((a, b) => a.start - b.start || b.end - a.end);
    const merged = [];
    intervals.forEach((seg) => {
      if (merged.length === 0 || seg.start >= merged[merged.length - 1].end) {
        merged.push(seg);
      }
    });

    let cursor = 0;
    merged.forEach((seg) => {
      if (seg.start > cursor) {
        el.highlightedSourceText.appendChild(
          document.createTextNode(originalText.slice(cursor, seg.start))
        );
      }
      const mark = createNode("mark", "vague-mark", originalText.slice(seg.start, seg.end));
      mark.title = `${seg.category}: ${seg.explanation}`;
      el.highlightedSourceText.appendChild(mark);
      cursor = seg.end;
    });

    if (cursor < originalText.length) {
      el.highlightedSourceText.appendChild(
        document.createTextNode(originalText.slice(cursor))
      );
    }
  }

  function renderVaguePhrases(originalText, vaguePhrases) {
    renderHighlightedSource(originalText, vaguePhrases);
    const count = vaguePhrases.length;
    el.vagueCountBadge.textContent = `${count} found`;
    el.vagueCountBadge.className = `count-badge ${count > 0 ? "badge-amber" : "badge-emerald"}`;
    el.vagueContainer.textContent = "";

    if (count === 0) {
      el.vagueContainer.appendChild(
        createNode(
          "div",
          "inline-success",
          "No common vague expressions were detected. Still verify measurable acceptance criteria before kickoff."
        )
      );
      return;
    }

    vaguePhrases.forEach((item) => {
      const box = createNode("div", "vague-item");
      const head = createNode("div", "vague-item-head");
      head.appendChild(createNode("span", "vague-phrase-chip", `"${item.phrase}"`));

      const chips = createNode("div", "vague-meta-chips");
      chips.appendChild(createNode("span", "mini-badge", item.category || "Ambiguity"));
      if (item.count > 1) {
        chips.appendChild(createNode("span", "mini-badge", `×${item.count}`));
      }
      head.appendChild(chips);
      box.appendChild(head);

      const exp = createNode("p");
      exp.appendChild(createNode("strong", "", "Why ambiguous: "));
      exp.appendChild(document.createTextNode(item.explanation));
      box.appendChild(exp);

      const why = createNode("p");
      why.appendChild(createNode("strong", "", "Why clarify: "));
      why.appendChild(document.createTextNode(item.why_clarification_needed));
      box.appendChild(why);

      el.vagueContainer.appendChild(box);
    });
  }

  function renderMissingInfo(missingItems) {
    const count = missingItems.length;
    el.missingCountBadge.textContent = `${count} gap${count === 1 ? "" : "s"}`;
    el.missingCountBadge.className = `count-badge ${count > 0 ? "badge-rose" : "badge-emerald"}`;
    el.missingContainer.textContent = "";

    if (count === 0) {
      el.missingContainer.appendChild(
        createNode(
          "div",
          "inline-success",
          "All 9 tracked project brief dimensions appear to be addressed in the client request."
        )
      );
      return;
    }

    missingItems.forEach((item) => {
      const isPartial =
        item.status === "Partially Provided" || item.status === "Needs Clarification";
      const box = createNode("div", `missing-item ${isPartial ? "is-partial" : ""}`);

      const head = createNode("div", "missing-item-head");
      head.appendChild(createNode("span", "missing-item-title", item.category));
      head.appendChild(
        createNode(
          "span",
          `priority-badge ${isPartial ? "priority-medium" : "priority-high"}`,
          item.status
        )
      );
      box.appendChild(head);
      box.appendChild(createNode("p", "", item.reason));
      el.missingContainer.appendChild(box);
    });
  }

  function renderQuestions(questions) {
    el.questionsContainer.textContent = "";
    const filtered =
      state.activePriority === "All"
        ? questions
        : questions.filter((q) => q.priority === state.activePriority);

    if (filtered.length === 0) {
      el.questionsContainer.appendChild(
        createNode(
          "p",
          "req-empty",
          `No ${state.activePriority === "All" ? "" : state.activePriority + " priority "}clarification questions for this request.`
        )
      );
      return;
    }

    filtered.forEach((q) => {
      const row = createNode("div", "question-item");
      const content = createNode("div", "question-content");

      const meta = createNode("div", "question-meta");
      const pClass =
        q.priority === "High"
          ? "priority-high"
          : q.priority === "Low"
            ? "priority-low"
            : "priority-medium";
      meta.appendChild(createNode("span", `priority-badge ${pClass}`, `${q.priority} Priority`));
      meta.appendChild(createNode("span", "question-category", q.category));
      content.appendChild(meta);
      content.appendChild(createNode("p", "question-text", q.question));
      row.appendChild(content);

      const copyBtn = createNode("button", "copy-icon-btn");
      copyBtn.type = "button";
      copyBtn.title = "Copy this question";
      copyBtn.setAttribute("aria-label", `Copy question: ${q.question}`);
      copyBtn.innerHTML =
        '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
      copyBtn.addEventListener("click", () => {
        copyTextToClipboard(q.question, "Question copied to clipboard.");
      });
      row.appendChild(copyBtn);

      el.questionsContainer.appendChild(row);
    });
  }

  function renderBriefPreview(brief) {
    el.panelPreviewBrief.textContent = "";
    const sections = brief?.sections || {};
    const notSpecified = "Not specified in client request — requires confirmation.";

    function addTextBlock(title, text, fullSpan = false) {
      const card = createNode("div", `preview-block ${fullSpan ? "full-span" : ""}`);
      card.appendChild(createNode("h3", "", title));
      card.appendChild(createNode("p", "", text || notSpecified));
      el.panelPreviewBrief.appendChild(card);
    }

    function addListBlock(title, items, fullSpan = false, emptyMsg = notSpecified) {
      const card = createNode("div", `preview-block ${fullSpan ? "full-span" : ""}`);
      card.appendChild(createNode("h3", "", title));
      if (!items || items.length === 0) {
        card.appendChild(createNode("p", "req-empty", emptyMsg));
      } else {
        const ul = createNode("ul");
        items.forEach((item) => ul.appendChild(createNode("li", "", item)));
        card.appendChild(ul);
      }
      el.panelPreviewBrief.appendChild(card);
    }

    addTextBlock("1. Project Overview", sections.project_overview, true);

    const combinedReq = [
      ...(sections.confirmed_requirements || []),
      ...(sections.requested_features || []).map((f) => `Feature: ${f}`),
    ];
    addListBlock("2. Confirmed Requirements", combinedReq);
    addListBlock("3. Deliverables", sections.deliverables);
    addListBlock("Website Pages", sections.pages, false, "No specific website pages explicitly named.");
    addListBlock("4. Constraints & Budget", sections.constraints);
    addListBlock("Timeline", sections.timeline);
    addListBlock("5. Responsibilities", sections.responsibilities, false, "No explicit ownership assigned — requires confirmation.");

    const missingLines = (sections.missing_information || []).map(
      (m) => `[${m.status}] ${m.category}: ${m.reason}`
    );
    addListBlock(
      "6. Missing Information",
      missingLines,
      false,
      "All 9 tracked project dimensions appear to be addressed."
    );
    addListBlock(
      "7. Items To Be Confirmed",
      sections.items_to_be_confirmed,
      false,
      "No ambiguous phrases detected."
    );

    const grouped = sections.clarification_questions || { High: [], Medium: [], Low: [] };
    const flatQuestions = [];
    ["High", "Medium", "Low"].forEach((level) => {
      (grouped[level] || []).forEach((q) => {
        flatQuestions.push(`[${level}] (${q.category}) ${q.question}`);
      });
    });
    addListBlock("8. Clarification Questions", flatQuestions, true, "No clarification questions generated.");
  }

  function renderAll(payload) {
    state.lastPayload = payload;
    state.activePriority = "All";
    el.filterPills.forEach((p) => {
      const active = p.dataset.priority === "All";
      p.classList.toggle("is-active", active);
      p.setAttribute("aria-selected", String(active));
    });

    const { original_request, analysis, brief } = payload;

    renderEngineBanner(analysis);
    renderMetrics(analysis);
    renderCoverage(analysis);
    renderRequirements(analysis.requirements);
    renderVaguePhrases(original_request, analysis.vague_phrases || []);
    renderMissingInfo(analysis.missing_information || []);
    renderQuestions(analysis.clarification_questions || []);

    state.originalBriefText = brief.editable_text || "";
    el.briefTextarea.value = state.originalBriefText;
    el.briefMetaInfo.textContent = `Generated ${brief.generated_at} · ${brief.engine_label}`;
    updateBriefStats();
    renderBriefPreview(brief);

    el.emptyStateSection.classList.add("hidden");
    el.resultsDashboard.classList.remove("hidden");
    enableNavLinks(true);

    el.resultsDashboard.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ============================================================
  // API Interaction
  // ============================================================
  async function analyzeRequest() {
    if (state.isAnalyzing) return;
    clearValidationError();

    const rawText = el.requestInput.value;
    const clientError = validateInputClient(rawText);
    if (clientError) {
      showValidationError(clientError);
      return;
    }

    const useAi = Boolean(el.useAiToggle && !el.useAiToggle.disabled && el.useAiToggle.checked);
    setLoading(true);

    try {
      const response = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_request: rawText,
          use_ai: useAi,
        }),
      });

      let data = null;
      try {
        data = await response.json();
      } catch {
        throw new Error("Server returned an unreadable response. Please try again.");
      }

      if (!response.ok || !data?.success) {
        throw new Error(data?.error || "Could not analyze the project request. Please check your input.");
      }

      setLoading(false);
      renderAll(data);
    } catch (err) {
      setLoading(false);
      if (state.lastPayload) {
        el.resultsDashboard.classList.remove("hidden");
      } else {
        el.emptyStateSection.classList.remove("hidden");
      }
      showValidationError(err.message || "Network error while contacting the ClearBrief server.");
    }
  }

  // ============================================================
  // Event Wiring
  // ============================================================
  el.form.addEventListener("submit", (event) => {
    event.preventDefault();
    analyzeRequest();
  });

  el.requestInput.addEventListener("input", () => {
    updateCharCounter();
    if (!el.validationAlert.classList.contains("hidden")) {
      clearValidationError();
    }
  });

  el.requestInput.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      analyzeRequest();
    }
  });

  el.clearBtn.addEventListener("click", () => {
    el.requestInput.value = "";
    updateCharCounter();
    clearValidationError();
    state.lastPayload = null;
    state.originalBriefText = "";
    el.briefTextarea.value = "";
    el.resultsDashboard.classList.add("hidden");
    el.emptyStateSection.classList.remove("hidden");
    enableNavLinks(false);
    el.requestInput.focus();
  });

  el.sampleButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      el.requestInput.value = btn.dataset.sampleText || "";
      updateCharCounter();
      clearValidationError();
      el.requestInput.focus();
      showToast(`Loaded "${btn.textContent.trim()}". Click Analyze Request to run.`);
    });
  });

  if (el.emptyTrySampleBtn) {
    el.emptyTrySampleBtn.addEventListener("click", () => {
      const firstSample = document.querySelector("[data-sample-text]");
      if (firstSample) {
        el.requestInput.value = firstSample.dataset.sampleText || "";
        updateCharCounter();
        clearValidationError();
        analyzeRequest();
      }
    });
  }

  el.filterPills.forEach((pill) => {
    pill.addEventListener("click", () => {
      state.activePriority = pill.dataset.priority || "All";
      el.filterPills.forEach((p) => {
        const active = p === pill;
        p.classList.toggle("is-active", active);
        p.setAttribute("aria-selected", String(active));
      });
      if (state.lastPayload) {
        renderQuestions(state.lastPayload.analysis.clarification_questions || []);
      }
    });
  });

  el.copyQuestionsBtn.addEventListener("click", () => {
    if (!state.lastPayload) return;
    const questions = state.lastPayload.analysis.clarification_questions || [];
    if (questions.length === 0) {
      showToast("No questions to copy.");
      return;
    }
    const formatted = questions
      .map((q, idx) => `${idx + 1}. [${q.priority}] (${q.category}) ${q.question}`)
      .join("\n");
    copyTextToClipboard(formatted, `Copied ${questions.length} clarification question(s).`);
  });

  el.briefTextarea.addEventListener("input", updateBriefStats);

  el.copyBriefBtn.addEventListener("click", () => {
    const content = el.briefTextarea.value.trim();
    if (!content) {
      showToast("Nothing to copy yet.");
      return;
    }
    copyTextToClipboard(el.briefTextarea.value, "Project brief copied to clipboard!");
  });

  el.downloadBriefBtn.addEventListener("click", () => {
    const content = el.briefTextarea.value;
    if (!content.trim()) {
      showToast("Nothing to download yet.");
      return;
    }
    const dateStamp = new Date().toISOString().slice(0, 10);
    const filename = `ClearBrief_Project_Brief_${dateStamp}.txt`;
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    showToast(`Downloaded ${filename}`);
  });

  if (el.downloadPdfBtn) {
    el.downloadPdfBtn.addEventListener("click", async () => {
      const content = el.briefTextarea.value;
      if (!content.trim()) {
        showToast("Nothing to export yet.");
        return;
      }
      const labelSpan = el.downloadPdfBtn.querySelector(".btn-pdf-label");
      const originalLabel = labelSpan ? labelSpan.textContent : "Download PDF";
      el.downloadPdfBtn.disabled = true;
      if (labelSpan) labelSpan.textContent = "Generating…";

      try {
        const response = await fetch("/api/export/pdf", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            brief_text: content,
            title: "ClearBrief — Project Brief",
            engine_label: state.lastPayload?.brief?.engine_label || "",
          }),
        });
        if (!response.ok) {
          let errMsg = "Failed to export PDF.";
          try {
            const errJson = await response.json();
            if (errJson?.error) errMsg = errJson.error;
          } catch {
            // keep default error message
          }
          throw new Error(errMsg);
        }
        const blob = await response.blob();
        const dateStamp = new Date().toISOString().slice(0, 10);
        const filename = `ClearBrief_Project_Brief_${dateStamp}.pdf`;
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        showToast(`Downloaded ${filename}`);
      } catch (err) {
        showToast(err.message || "Could not export PDF. Try Download TXT instead.");
      } finally {
        el.downloadPdfBtn.disabled = false;
        if (labelSpan) labelSpan.textContent = originalLabel;
      }
    });
  }

  el.resetBriefBtn.addEventListener("click", () => {
    if (!state.originalBriefText) return;
    el.briefTextarea.value = state.originalBriefText;
    updateBriefStats();
    showToast("Brief reset to the originally generated version.");
  });

  function switchBriefTab(mode) {
    const isEdit = mode === "edit";
    el.tabEditBrief.classList.toggle("is-active", isEdit);
    el.tabEditBrief.setAttribute("aria-selected", String(isEdit));
    el.tabPreviewBrief.classList.toggle("is-active", !isEdit);
    el.tabPreviewBrief.setAttribute("aria-selected", String(!isEdit));
    el.panelEditBrief.classList.toggle("hidden", !isEdit);
    el.panelPreviewBrief.classList.toggle("hidden", isEdit);
  }

  el.tabEditBrief.addEventListener("click", () => switchBriefTab("edit"));
  el.tabPreviewBrief.addEventListener("click", () => switchBriefTab("preview"));

  // Initial counter sync
  updateCharCounter();
})();
