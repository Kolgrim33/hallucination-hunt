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
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// Load initial health, policies, practice items
async function init() {
  try {
    const health = await apiFetch("/api/health");
    updateCaimexBadge(health.caimex);
    document.getElementById("amendments-pill").textContent =
      `${health.corpus.amendments} Amendments Active`;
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
      opt.textContent = `${it.item_id}: ${it.question.slice(0, 58)}${it.question.length > 58 ? "..." : ""}`;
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
    label.textContent = `CAIMEX: ${cfg.model}`;
    keyStatus.textContent = `Current key: ${cfg.api_key_masked}`;
  } else {
    dot.classList.remove("connected");
    label.textContent = "Local Mode · Connect CAIMEX";
    keyStatus.textContent = "No CAIMEX API key set (running offline deterministic engine).";
  }
}

// Presets
document.querySelectorAll(".chip[data-preset]").forEach((btn) => {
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
  hideBanners();
  document.getElementById("input-text").focus();
});

document.getElementById("verify-btn").addEventListener("click", runVerify);
document.getElementById("input-text").addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runVerify();
  }
});

function hideBanners() {
  document.getElementById("warning-banner").classList.add("hidden");
  document.getElementById("error-banner").classList.add("hidden");
}

async function runVerify() {
  const text = document.getElementById("input-text").value.trim();
  const mode = document.getElementById("verify-mode").value;
  hideBanners();

  if (!text) {
    const err = document.getElementById("error-banner");
    err.textContent = "Please paste a sentence or AI answer to verify.";
    err.classList.remove("hidden");
    return;
  }

  const btn = document.getElementById("verify-btn");
  btn.disabled = true;
  btn.textContent = "Checking...";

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
      : `Local BM25 + Rules Engine · 0 API tokens`;

  const list = document.getElementById("claims-list");
  list.innerHTML = "";

  if (!data.claims.length) {
    list.innerHTML = `<div class="bench-placeholder">No verifiable claims detected in the input.</div>`;
    return;
  }

  data.claims.forEach((c) => {
    const isTrue = c.verdict === "TRUE";
    const card = document.createElement("article");
    card.className = `claim-card ${isTrue ? "verdict-true" : "verdict-false"}`;

    const clauseHtml = c.clause_ref
      ? `<span class="clause-badge">Clause ${esc(c.clause_ref)}</span>`
      : `<span class="clause-badge">No Supporting Clause</span>`;

    const errHtml =
      !isTrue && c.error_type
        ? `<span class="error-badge">${esc(errorLabel(c.error_type))}</span>`
        : "";

    const quoteHtml = c.matched_quote
      ? `<div class="quote-box">
           <div class="quote-meta">${esc(c.policy_title || "Effective Policy")} · Clause ${esc(c.clause_id || c.clause_ref)}</div>
           <div>${esc(c.matched_quote)}</div>
         </div>`
      : "";

    card.innerHTML = `
      <div class="claim-top">
        <div class="badges">
          <span class="verdict-badge ${isTrue ? "true" : "false"}">${esc(c.verdict)}</span>
          ${clauseHtml}
          ${errHtml}
        </div>
        <span class="claim-id">${esc(c.claim_id)}</span>
      </div>
      <p class="claim-text">${esc(c.claim_text)}</p>
      <p class="claim-explanation">${esc(c.explanation)}</p>
      ${quoteHtml}
    `;
    list.appendChild(card);
  });
}

function renderAmendments(amendments) {
  const el = document.getElementById("amendments-list");
  el.innerHTML = amendments
    .map(
      (a) => `
      <div class="amendment-card">
        <div class="amendment-head">
          <span class="clause-badge">${esc(a.amendment_id)} · Clause ${esc(a.clause_id)}</span>
          <span class="claim-id">Eff. ${esc(a.effective_date)}</span>
        </div>
        <div style="font-size: 14px; font-weight: 600;">${esc(a.policy_name)}</div>
        <div class="diff-row">
          <span class="diff-old">${esc(a.old_text)}</span>
          <span>&rarr;</span>
          <span class="diff-new">${esc(a.new_text)}</span>
        </div>
      </div>`
    )
    .join("");
}

function renderPolicies(clauses) {
  const el = document.getElementById("policies-list");
  if (!clauses.length) {
    el.innerHTML = `<div class="bench-placeholder">No matching clauses found.</div>`;
    return;
  }
  el.innerHTML = clauses
    .map((c) => {
      const amBadge = c.is_amended
        ? `<span class="error-badge">Amended by ${esc(c.amendment.amendment_id)}</span>`
        : "";
      const origHtml = c.is_amended
        ? `<div class="orig-note"><strong>Superseded original:</strong> ${esc(c.original_text)}</div>`
        : "";
      return `
        <div class="clause-row ${c.is_amended ? "amended" : ""}">
          <div class="clause-row-head">
            <div class="badges">
              <span class="clause-badge">Clause ${esc(c.clause_id)}</span>
              <strong style="font-size:13px">${esc(c.policy_title)}</strong>
              ${amBadge}
            </div>
            <span class="claim-id">Owner: ${esc(c.policy_owner)}</span>
          </div>
          <div style="font-size:14px">${esc(c.effective_text)}</div>
          ${origHtml}
        </div>`;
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
  btn.textContent = "Running...";
  out.innerHTML = `<div class="bench-placeholder">Evaluating all 20 practice answers (84 claims)...</div>`;

  try {
    const r = await apiFetch("/api/benchmark", {
      method: "POST",
      body: JSON.stringify({ mode }),
    });
    const errRows = Object.entries(r.by_error_type)
      .map(
        ([k, v]) =>
          `<span class="chip">${esc(errorLabel(k))}: <strong>${v.caught}/${v.total}</strong></span>`
      )
      .join(" ");

    const itemRows = r.items
      .map(
        (it) => `
        <tr>
          <td><code>${esc(it.item_id)}</code></td>
          <td>${esc(it.question)}</td>
          <td><span class="verdict-badge ${it.correct === it.total ? "true" : "false"}">${it.correct}/${it.total}</span></td>
        </tr>`
      )
      .join("");

    out.innerHTML = `
      <div class="stats-grid">
        <div class="stat-card stat-true">
          <span class="stat-label">Verdict Accuracy</span>
          <strong class="stat-val">${r.verdict_accuracy_pct}%</strong>
          <span class="stat-sub">${r.verdict_correct}/${r.total_claims} claims correct</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">Valid Clause Citations</span>
          <strong class="stat-val">${r.supported_ref_pct}%</strong>
          <span class="stat-sub">${r.supported_ref_correct}/${r.supported_total} TRUE claims grounded</span>
        </div>
        <div class="stat-card stat-false">
          <span class="stat-label">Hallucinations Caught</span>
          <strong class="stat-val">${r.unsupported_caught_pct}%</strong>
          <span class="stat-sub">${r.unsupported_caught}/${r.unsupported_total} FALSE claims caught</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">Total Runtime</span>
          <strong class="stat-val">${r.total_latency_ms} ms</strong>
          <span class="stat-sub">Mode: ${esc(r.mode)} · Tokens: ${r.total_tokens}</span>
        </div>
      </div>
      <div class="presets-bar" style="margin-top:8px">
        <span class="presets-label">By Error Category:</span>
        ${errRows}
      </div>
      <table class="bench-table">
        <thead>
          <tr><th>Item</th><th>Question</th><th>Score</th></tr>
        </thead>
        <tbody>${itemRows}</tbody>
      </table>
    `;
  } catch (exc) {
    out.innerHTML = `<div class="banner banner-error">${esc(exc.message)}</div>`;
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
  box.className = "banner banner-ok";
  box.textContent = "CAIMEX settings saved.";
});

document.getElementById("test-config-btn").addEventListener("click", async () => {
  // Save first if user typed a new key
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
  box.className = "banner banner-warn";
  box.textContent = "Testing CAIMEX connection...";

  try {
    const test = await apiFetch("/api/config/test", { method: "POST", body: "{}" });
    box.className = "banner banner-ok";
    box.textContent = `Connected! Model: ${test.model} (${test.latency_ms} ms)`;
  } catch (exc) {
    box.className = "banner banner-error";
    box.textContent = `Connection failed: ${exc.message}`;
  }
});

init();
