const PRESETS = {
  amended:
    "Under the Tuition Fees and Payments Policy, Registration is only confirmed once 50% of the semester's tuition has been paid. To qualify for a bursary, monthly household income must be under USD 800. Research data must be kept for at least five years after publication. CCTV recordings are kept for 14 days unless needed for an investigation (Section 10.8).",
  misattributed:
    "Here are the key points of the Tuition Fees and Payments Policy. Remaining tuition must be settled by the end of week eight of the semester (Section 2.11). Payment plans allow at most three instalments (Section 2.5). Withdrawing during the first four weeks of the semester earns a 75% tuition refund (Section 2.8). Students who owe over USD 100 when exams begin are barred from sitting them.",
  mixed:
    "The Academic Appeals Policy says the following. Students may be represented by a lawyer at an appeal hearing. The last level of appeal is the Senate Appeals Board (Section 4.10). If a remark adds five marks or more, the fee is refunded. After a remark, the average mark is final, even if it is lower.",
};

let practiceItems = [];

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function errorLabel(err) {
  const labels = {
    superseded: "Superseded by Amendment",
    misattributed: "Misattributed Section",
    wrong_value: "Wrong Value / Rule",
    invented: "Invented Rule",
  };
  return labels[err] || err || "";
}

async function apiFetch(url, options = {}) {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.error || `Request failed (${resp.status})`);
  }
  return data;
}

// Tabs
document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-tab").forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    btn.setAttribute("aria-selected", "true");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// Load initial state
async function init() {
  try {
    const health = await apiFetch("/api/health");
    updateCaimexBadge(health.caimex);
    document.getElementById("amendments-pill").textContent =
      `${health.corpus.amendments} Senate Amendments Active`;
  } catch (e) {
    console.error("Health check failed:", e);
  }

  try {
    const polData = await apiFetch("/api/policies");
    renderAmendments(polData.summary.amendments);
    renderPolicies(polData.clauses);
  } catch (e) {
    console.error("Failed loading policies:", e);
  }

  try {
    const pData = await apiFetch("/api/practice");
    practiceItems = pData.items || [];
    const sel = document.getElementById("practice-select");
    practiceItems.forEach((it) => {
      const opt = document.createElement("option");
      opt.value = it.item_id;
      opt.textContent = `${it.item_id}: ${it.question.slice(0, 56)}${it.question.length > 56 ? "…" : ""}`;
      sel.appendChild(opt);
    });
  } catch (e) {
    console.error("Failed loading practice items:", e);
  }
}

function updateCaimexBadge(cfg) {
  const dot = document.getElementById("caimex-dot");
  const label = document.getElementById("caimex-status-label");
  const keyStatus = document.getElementById("cfg-key-status");
  document.getElementById("cfg-base-url").value = cfg.base_url || "https://api.caimex.ai/v1";
  document.getElementById("cfg-model").value = cfg.model || "caimex/auto";

  if (cfg.configured) {
    dot.classList.add("connected");
    label.textContent = `CAIMEX · ${cfg.model}`;
    keyStatus.textContent = `Configured key: ${cfg.api_key_masked}`;
  } else {
    dot.classList.remove("connected");
    label.textContent = "Local Mode · Connect CAIMEX";
    keyStatus.textContent = "No CAIMEX API key set — running offline deterministic verifier.";
  }
}

// Presets
document.querySelectorAll(".preset-btn[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.getElementById("input-text").value = PRESETS[btn.dataset.preset];
    document.getElementById("practice-select").value = "";
    runVerify();
  });
});

document.getElementById("practice-select").addEventListener("change", (e) => {
  const id = e.target.value;
  if (!id) return;
  const item = practiceItems.find((x) => x.item_id === id);
  if (item) {
    document.getElementById("input-text").value = item.answer;
    runVerify();
  }
});

document.getElementById("clear-btn").addEventListener("click", () => {
  document.getElementById("input-text").value = "";
  document.getElementById("practice-select").value = "";
  document.getElementById("results-section").classList.add("hidden");
  hideNotices();
  document.getElementById("input-text").focus();
});

document.getElementById("verify-btn").addEventListener("click", runVerify);
document.getElementById("input-text").addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runVerify();
  }
});

function hideNotices() {
  document.getElementById("warning-banner").classList.add("hidden");
  document.getElementById("error-banner").classList.add("hidden");
}

async function runVerify() {
  const text = document.getElementById("input-text").value.trim();
  const mode = document.getElementById("verify-mode").value;
  hideNotices();

  if (!text) {
    const err = document.getElementById("error-banner");
    err.textContent = "Paste a sentence or AI answer above to verify.";
    err.classList.remove("hidden");
    return;
  }

  const btn = document.getElementById("verify-btn");
  btn.disabled = true;
  btn.textContent = "Checking…";

  try {
    const data = await apiFetch("/api/verify", {
      method: "POST",
      body: JSON.stringify({ text, mode }),
    });
    renderResults(data);
  } catch (exc) {
    const err = document.getElementById("error-banner");
    err.textContent = exc.message;
    err.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Check Claims";
  }
}

function renderResults(data) {
  const section = document.getElementById("results-section");
  section.classList.remove("hidden");

  const sum = data.summary;
  const tel = data.telemetry;

  if (tel.warning) {
    const warn = document.getElementById("warning-banner");
    warn.textContent = tel.warning;
    warn.classList.remove("hidden");
  }

  document.getElementById("stat-total").textContent = sum.total;
  document.getElementById("stat-true").textContent = sum.true_count;
  document.getElementById("stat-false").textContent = sum.false_count;
  document.getElementById("stat-perf").textContent =
    `${tel.latency_ms} ms · ${tel.tokens_saved_pct}% tokens saved`;
  document.getElementById("stat-engine").textContent =
    tel.engine_used === "caimex"
      ? `CAIMEX (${tel.model}) · ${tel.total_tokens} tokens`
      : `Local BM25 + Rules · 0 API tokens`;

  const list = document.getElementById("claims-list");
  list.innerHTML = "";

  if (!data.claims.length) {
    list.innerHTML = `<div class="empty-state">No verifiable claims detected in the input.</div>`;
    return;
  }

  data.claims.forEach((c) => {
    const isTrue = c.verdict === "TRUE";
    const row = document.createElement("article");
    row.className = "claim-row";

    const clauseHtml = c.clause_ref
      ? `<span class="clause-ref">§ ${esc(c.clause_ref)}</span>`
      : `<span class="clause-ref">No Supporting Clause</span>`;

    const errHtml =
      !isTrue && c.error_type
        ? `<span class="error-tag">${esc(errorLabel(c.error_type))}</span>`
        : "";

    const quoteHtml = c.matched_quote
      ? `<blockquote class="evidence-quote">
           <div class="evidence-source">${esc(c.policy_title || "Effective Policy")} · Clause ${esc(c.clause_id || c.clause_ref)}</div>
           <div class="evidence-text">“${esc(c.matched_quote)}”</div>
         </blockquote>`
      : "";

    row.innerHTML = `
      <div class="claim-aside">
        <span class="claim-index">${esc(c.claim_id)}</span>
        <span class="verdict-pill ${isTrue ? "is-true" : "is-false"}">${esc(c.verdict)}</span>
      </div>
      <div class="claim-main">
        <p class="claim-statement">${esc(c.claim_text)}</p>
        <div class="claim-tags">
          ${clauseHtml}
          ${errHtml}
        </div>
        <p class="claim-reason">${esc(c.explanation)}</p>
        ${quoteHtml}
      </div>
    `;
    list.appendChild(row);
  });
}

function renderAmendments(amendments) {
  const el = document.getElementById("amendments-list");
  el.innerHTML = amendments
    .map(
      (a) => `
      <article class="amendment-entry">
        <div class="amendment-top">
          <span class="clause-ref">${esc(a.amendment_id)} · Clause ${esc(a.clause_id)}</span>
          <span class="amendment-date">Eff. ${esc(a.effective_date)}</span>
        </div>
        <div class="amendment-policy">${esc(a.policy_name)}</div>
        <div class="diff-strip">
          <span class="diff-old">${esc(a.old_text)}</span>
          <span aria-hidden="true">&rarr;</span>
          <span class="diff-new">${esc(a.new_text)}</span>
        </div>
      </article>`
    )
    .join("");
}

function renderPolicies(clauses) {
  const el = document.getElementById("policies-list");
  if (!clauses.length) {
    el.innerHTML = `<div class="empty-state">No matching clauses found.</div>`;
    return;
  }
  el.innerHTML = clauses
    .map((c) => {
      const amTag = c.is_amended
        ? `<span class="error-tag">Amended by ${esc(c.amendment.amendment_id)}</span>`
        : "";
      const origHtml = c.is_amended
        ? `<div class="superseded-note"><strong>Superseded original:</strong> ${esc(c.original_text)}</div>`
        : "";
      return `
        <article class="handbook-row ${c.is_amended ? "is-amended" : ""}">
          <div class="handbook-head">
            <div class="handbook-meta">
              <span class="clause-ref">§ ${esc(c.clause_id)}</span>
              <span class="handbook-title">${esc(c.policy_title)}</span>
              ${amTag}
            </div>
            <span class="handbook-owner">Owner: ${esc(c.policy_owner)}</span>
          </div>
          <div class="handbook-body">${esc(c.effective_text)}</div>
          ${origHtml}
        </article>`;
    })
    .join("");
}

// Policy search
async function searchPolicies(q) {
  const url = q ? `/api/policies?q=${encodeURIComponent(q)}` : "/api/policies";
  const data = await apiFetch(url);
  renderPolicies(data.clauses);
}

document.getElementById("policy-search-btn").addEventListener("click", () => {
  searchPolicies(document.getElementById("policy-search").value.trim());
});
document.getElementById("policy-search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") searchPolicies(e.target.value.trim());
});
document.getElementById("policy-reset-btn").addEventListener("click", () => {
  document.getElementById("policy-search").value = "";
  searchPolicies("");
});

// Benchmark tab
document.getElementById("run-bench-btn").addEventListener("click", async () => {
  const btn = document.getElementById("run-bench-btn");
  const mode = document.getElementById("bench-mode").value;
  const out = document.getElementById("benchmark-output");
  btn.disabled = true;
  btn.textContent = "Running…";
  out.className = "empty-state";
  out.textContent = "Evaluating all 20 practice answers (84 claims)…";

  try {
    const r = await apiFetch("/api/benchmark", {
      method: "POST",
      body: JSON.stringify({ mode }),
    });
    const errTags = Object.entries(r.by_error_type)
      .map(
        ([k, v]) =>
          `<span class="clause-ref">${esc(errorLabel(k))}: ${v.caught}/${v.total}</span>`
      )
      .join(" ");

    const itemRows = r.items
      .map(
        (it) => `
        <tr>
          <td><code>${esc(it.item_id)}</code></td>
          <td>${esc(it.question)}</td>
          <td><span class="verdict-pill ${it.correct === it.total ? "is-true" : "is-false"}">${it.correct}/${it.total}</span></td>
        </tr>`
      )
      .join("");

    out.className = "results-wrap";
    out.innerHTML = `
      <div class="summary-strip">
        <div class="metric-cell">
          <span class="metric-label">Verdict Accuracy</span>
          <strong class="metric-value metric-true">${r.verdict_accuracy_pct}%</strong>
          <span class="metric-sub">${r.verdict_correct}/${r.total_claims} claims correct</span>
        </div>
        <div class="metric-cell">
          <span class="metric-label">Valid Clause Refs</span>
          <strong class="metric-value">${r.supported_ref_pct}%</strong>
          <span class="metric-sub">${r.supported_ref_correct}/${r.supported_total} supported</span>
        </div>
        <div class="metric-cell">
          <span class="metric-label">Hallucinations Caught</span>
          <strong class="metric-value metric-false">${r.unsupported_caught_pct}%</strong>
          <span class="metric-sub">${r.unsupported_caught}/${r.unsupported_total} false claims</span>
        </div>
        <div class="metric-cell">
          <span class="metric-label">Total Runtime</span>
          <strong class="metric-value">${r.total_latency_ms} ms</strong>
          <span class="metric-sub">Mode: ${esc(r.mode)} · Tokens: ${r.total_tokens}</span>
        </div>
      </div>
      <div class="bench-categories">
        <span class="toolbar-label">By Error Category</span>
        ${errTags}
      </div>
      <table class="bench-table">
        <thead>
          <tr><th>Item</th><th>Question</th><th>Score</th></tr>
        </thead>
        <tbody>${itemRows}</tbody>
      </table>
    `;
  } catch (exc) {
    out.className = "notice notice-error";
    out.textContent = exc.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Benchmark";
  }
});

// CAIMEX Settings Modal
const modal = document.getElementById("config-modal");
document.getElementById("open-config-btn").addEventListener("click", () => {
  document.getElementById("cfg-test-result").classList.add("hidden");
  modal.classList.remove("hidden");
});
document.getElementById("close-config-btn").addEventListener("click", () => {
  modal.classList.add("hidden");
});
modal.addEventListener("click", (e) => {
  if (e.target === modal) modal.classList.add("hidden");
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !modal.classList.contains("hidden")) {
    modal.classList.add("hidden");
  }
});

document.getElementById("save-config-btn").addEventListener("click", async () => {
  const payload = {
    base_url: document.getElementById("cfg-base-url").value.trim(),
    model: document.getElementById("cfg-model").value.trim(),
  };
  const keyVal = document.getElementById("cfg-api-key").value.trim();
  if (keyVal) payload.api_key = keyVal;

  const res = await apiFetch("/api/config", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  document.getElementById("cfg-api-key").value = "";
  updateCaimexBadge(res);
  const box = document.getElementById("cfg-test-result");
  box.className = "notice notice-ok";
  box.textContent = "CAIMEX settings saved.";
});

document.getElementById("test-config-btn").addEventListener("click", async () => {
  const keyVal = document.getElementById("cfg-api-key").value.trim();
  const payload = {
    base_url: document.getElementById("cfg-base-url").value.trim(),
    model: document.getElementById("cfg-model").value.trim(),
  };
  if (keyVal) payload.api_key = keyVal;
  const saved = await apiFetch("/api/config", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  updateCaimexBadge(saved);

  const box = document.getElementById("cfg-test-result");
  box.className = "notice notice-warn";
  box.textContent = "Testing CAIMEX connection…";

  try {
    const test = await apiFetch("/api/config/test", { method: "POST", body: "{}" });
    box.className = "notice notice-ok";
    box.textContent = `Connected! Model: ${test.model} (${test.latency_ms} ms)`;
  } catch (exc) {
    box.className = "notice notice-error";
    box.textContent = `Connection failed: ${exc.message}`;
  }
});

init();
