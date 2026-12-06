# Hallucination Hunt — Mopane University 2026 Policy Claim Verifier

Built for **Stage 1 · Tertiary: Hallucination Hunt**.

A fast, local, zero-dependency claim-verification app that takes any AI-generated answer or sentence about **Mopane University's 2026 policies**, splits it into individual claims, applies the **2026 Senate Amendments Register**, and marks every claim **TRUE** or **FALSE** with the exact proving clause number (and amendment ID).

---

## Key Capabilities

- **Amendments Register First (`A1`–`A12`):** Automatically parses `99_amendments_register_2026.md` and compiles all 12 Senate amendments directly onto the 14 base policies (112 numbered clauses). Keeps both effective and superseded wording so outdated claims are immediately flagged as **Superseded**.
- **Catches All 4 Hallucination Traps:**
  1. **Superseded (`A1`–`A12`):** Quoting pre-amendment policy figures (e.g., `50%` instead of `60%` under `2.4 / A2`, or `USD 600` instead of `USD 800` under `12.5 / A10`).
  2. **Misattributed Citations:** Real rules paired with the wrong section number (e.g., citing `Section 2.11` for a rule in `Clause 2.5`).
  3. **Wrong Values / Roles / Conditions:** Subtle tweaks to numbers, deadlines, times, durations, decision-making officers (`Finance Committee` vs `Bursar`), or qualifiers (`average mark` vs `new mark`, `repair only` vs `repair or replacement`).
  4. **Invented Rules:** Plausible-sounding policies that do not exist anywhere in the handbook.
- **Fast & Token-Efficient Hybrid CAIMEX Architecture:** Instead of sending all ~30 pages (~9,300 tokens) to the LLM on every query, an in-memory BM25 + normalized-unit retriever selects only the **Top-5 candidate clauses per claim** (100% Recall@5 on the practice set) and verifies all claims in **one compact batched CAIMEX call** — cutting prompt tokens by ~80–85% and returning answers in seconds.
- **Zero External Dependencies:** Runs on stock Python 3 standard library (`http.server`, `urllib.request`, `json`, `re`). Starts in <50 ms with no `pip install` needed.
- **Judge-Ready Web UI:** Includes live prompt input, one-click demo presets, interactive Amendments Register viewer, searchable 112-clause Policy Handbook, live 84-claim practice benchmark runner, and in-browser CAIMEX API settings.

---

## Practice Benchmark Results (20 Answers · 84 Claims)

Measured with `python3 scripts/benchmark.py --mode local`:

| Metric | Score |
|---|---|
| Claim Splitter Exact Match | **20 / 20 (100.0%)** |
| BM25 Retrieval Recall@1 | **49 / 49 (100.0%)** |
| BM25 Retrieval Recall@5 | **49 / 49 (100.0%)** |
| Verdict Accuracy (TRUE / FALSE) | **84 / 84 (100.0%)** |
| TRUE Claims with Valid Clause Ref | **49 / 49 (100.0%)** |
| Hallucinations Caught (`superseded` 4/4, `misattributed` 6/6, `wrong_value` 18/18, `invented` 7/7) | **35 / 35 (100.0%)** |

---

## Quick Start

### 1. Configure CAIMEX (Competition Mode)
Copy `.env.example` to `.env` and add your CAIMEX key (or enter it live in the UI via **CAIMEX Settings**):

```bash
cp .env.example .env
# Edit .env and set CAIMEX_API_KEY=...
```

Default CAIMEX OpenAI-compatible settings:
- `CAIMEX_BASE_URL=https://api.caimex.ai/v1`
- `CAIMEX_MODEL=caimex/auto`

### 2. Launch the App
```bash
./run.sh
# or: python3 app.py
```

Open **http://127.0.0.1:8000** in your browser.

### 3. Run Tests & Benchmark
```bash
python3 -m unittest discover -s tests -v
python3 scripts/benchmark.py --mode local
# Or benchmark with CAIMEX once CAIMEX_API_KEY is set:
python3 scripts/benchmark.py --mode caimex
```

---

## Architecture

```
Pasted Answer
     │
     ▼
1. Claim Splitter (engine/claim_splitter.py)
   - Strips intro fluff ("Here are the key points...", "According to...")
   - Splits into atomic claims & extracts inline citations (Section X.Y / Amendment A#)
     │
     ▼
2. Compiled Policy Store + BM25 Retriever (engine/policy_store.py)
   - 14 policies (112 statements) + 12 Senate amendments pre-applied
   - Indexes both effective & superseded wording; retrieves Top-5 clauses/claim
   - Force-includes any explicitly cited clause to catch misattributions
     │
     ▼
3. Batched CAIMEX Verifier + Deterministic Guardrails (engine/verifier.py)
   - Sends ONE compact JSON batch to CAIMEX (/v1/chat/completions)
   - Guardrails validate clause IDs against the handbook & enforce citation fidelity
   - Offline Local Deterministic Verifier (engine/local_verifier.py) available as fallback
     │
     ▼
4. Judge Demo UI (web/index.html, app.py)
   - Per-claim TRUE / FALSE badge, proving Clause + Amendment ID, error type & verbatim quote
```

---

## Project Structure

```
hallucination-hunt/
├── app.py                  # Zero-dependency HTTP server & REST API
├── run.sh                  # One-command launcher
├── engine/
│   ├── policy_store.py     # Policy parser, Amendments compiler, BM25 retriever
│   ├── claim_splitter.py   # Claim decomposition & inline citation extractor
│   ├── caimex_client.py    # OpenAI-compatible CAIMEX API client
│   ├── local_verifier.py   # Offline deterministic fact/amendment/citation verifier
│   └── verifier.py         # Hybrid CAIMEX + guardrail orchestrator
├── web/
│   ├── index.html          # Judge-ready live demo UI
│   ├── styles.css          # High-contrast dashboard styling
│   └── app.js              # Interactive frontend logic
├── scripts/
│   └── benchmark.py        # 84-claim practice evaluation harness
├── tests/
│   └── test_engine.py      # Unit & integration test suite
└── data/
    └── Stage1-Tertiary-Hallucination-Hunt/
```
