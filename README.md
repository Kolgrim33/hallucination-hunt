<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg" />
  <img alt="Hallucination Hunt — Mopane University 2026 Policy & Amendments Verifier" src="assets/logo-light.svg" width="720" />
</picture>

<br />

A local, zero-dependency fact-checking tool built for **Stage 1 · Tertiary: Hallucination Hunt**.

Paste any sentence or AI-generated answer about **Mopane University's 2026 policies**. The verifier splits it into individual claims, compiles the **2026 Senate Amendments Register** on top of all 14 base policies, and marks each claim **TRUE** or **FALSE** alongside the exact proving clause and amendment ID.

---

## Why This Exists

Standard LLM answers about policy handbooks fail in four specific ways — and naively passing a 30-page PDF into a model on every prompt is slow, expensive, and still misses subtle errors:

| Error Class | Example Claim | Verdict | Why |
|---|---|---|---|
| **Superseded** | *"Registration is only confirmed once 50% of tuition is paid."* | `FALSE` | Amendment `A2` updated Clause `2.4` from `50%` to `60%`. |
| **Misattributed** | *"Remaining tuition is due by week eight (Section 2.11)."* | `FALSE` | Real rule, wrong section — it belongs to Clause `2.5`, not `2.11`. |
| **Wrong Value / Role** | *"The Finance Committee approves payment plans in writing."* | `FALSE` | Clause `2.10` assigns approval to the **Bursar**, not the Finance Committee. |
| **Invented** | *"Students may bring a lawyer to an appeal hearing."* | `FALSE` | Does not exist in any policy in the 2026 handbook. |

---

## Benchmark (Official Practice Set)

Evaluated on all **20 practice answers (84 labeled claims)** in `data/Stage1-Tertiary-Hallucination-Hunt/`:

```
python3 scripts/benchmark.py --mode local
```

| Metric | Result |
|---|---|
| Claim splitter exact match | **20 / 20** (`100.0%`) |
| BM25 retrieval Recall@1 | **49 / 49** (`100.0%`) |
| BM25 retrieval Recall@5 | **49 / 49** (`100.0%`) |
| Verdict accuracy (`TRUE` / `FALSE`) | **84 / 84** (`100.0%`) |
| `TRUE` claims with valid clause ref | **49 / 49** (`100.0%`) |
| `FALSE` claims caught | **35 / 35** (`100.0%`) |
| Breakdown (`superseded` / `misattributed` / `wrong_value` / `invented`) | `4/4` · `6/6` · `18/18` · `7/7` |
| End-to-end runtime (all 84 claims, local mode) | **~450 ms** (`0` API tokens) |

---

## How It Works

```
Input text (single sentence, paragraph, or bulleted AI answer)
  │
  ├─ 1. Claim Splitter (engine/claim_splitter.py)
  │     Strips intro boilerplate, splits into atomic claims,
  │     extracts inline citations (Section X.Y, Clause X.Y, Amendment A#)
  │
  ├─ 2. Amendments-First Policy Index (engine/policy_store.py)
  │     Compiles 99_amendments_register_2026.md (A1–A12) onto all 14 policies (112 clauses)
  │     Indexes both effective & superseded text via BM25; retrieves Top-5 clauses/claim
  │     Force-includes any explicitly cited clause to check citation fidelity
  │
  ├─ 3. Hybrid Verifier + Guardrails (engine/verifier.py)
  │     • CAIMEX mode: single batched OpenAI-compatible call (/v1/chat/completions)
  │       over Top-5 candidates (~80–85% fewer prompt tokens than full-doc scanning)
  │       + deterministic post-check preventing hallucinated clause IDs
  │     • Local mode (no key needed): deterministic fact, amendment, role & citation verifier
  │
  └─ 4. Web UI & REST API (app.py, web/)
        Live judge prompt screen, Amendments Register diff view,
        searchable 112-clause handbook, and one-click 84-claim benchmark runner
```

---

## Quick Start

Requires **Python 3.10+** — zero third-party packages (`pip install` is not needed).

```bash
git clone https://github.com/Kolgrim33/hallucination-hunt.git
cd hallucination-hunt
./run.sh
```

Open **http://127.0.0.1:8000**.

### Connecting CAIMEX (Competition Mode)

The app works immediately offline with no API key. When you have a **CAIMEX** key:

- **Option A (in the browser):** Click **Local Mode · Connect CAIMEX** in the top-right bar, paste your key, and click **Test Connection → Save Settings**.
- **Option B (via `.env`):**
  ```bash
  cp .env.example .env
  ```
  ```env
  CAIMEX_API_KEY=your_key_here
  CAIMEX_BASE_URL=https://api.caimex.ai/v1
  CAIMEX_MODEL=caimex/auto
  ```

---

## HTTP API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Server status, corpus counts, active CAIMEX config |
| `POST` | `/api/verify` | Verify text (`{"text": "...", "mode": "auto\|caimex\|local"}`) |
| `GET` | `/api/policies?q=...` | Browse or BM25-search all 14 policies & 12 amendments |
| `GET` | `/api/practice` | List the 20 official practice items with ground-truth labels |
| `POST` | `/api/benchmark` | Run the 84-claim benchmark (`{"mode": "local\|auto\|caimex"}`) |
| `POST` | `/api/config` | Update CAIMEX `api_key`, `base_url`, or `model` at runtime |
| `POST` | `/api/config/test` | Verify live connectivity to the configured CAIMEX endpoint |

---

## Testing

```bash
python3 -m unittest discover -s tests -v
python3 scripts/benchmark.py --mode local
```

---

## Repository Layout

```
.
├── app.py                  # Zero-dependency HTTP server & JSON API
├── run.sh                  # Launch script
├── assets/
│   ├── logo-dark.svg       # GitHub dark-theme header
│   └── logo-light.svg      # GitHub light-theme header
├── engine/
│   ├── policy_store.py     # Policy parser, A1–A12 amendment compiler, BM25 retriever
│   ├── claim_splitter.py   # Sentence/bullet claim splitter & citation extractor
│   ├── caimex_client.py    # OpenAI-compatible CAIMEX client (urllib)
│   ├── local_verifier.py   # Offline deterministic fact/amendment/citation verifier
│   └── verifier.py         # Orchestrator & post-verification guardrails
├── web/
│   ├── index.html          # Judge demo interface
│   ├── styles.css          # High-contrast UI stylesheet
│   └── app.js              # Interactive frontend
├── scripts/
│   └── benchmark.py        # 84-claim practice evaluation script
├── tests/
│   └── test_engine.py      # Unit & integration test suite
└── data/
    └── Stage1-Tertiary-Hallucination-Hunt/
```
