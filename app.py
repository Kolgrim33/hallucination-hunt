#!/usr/bin/env python3
"""Mopane University Hallucination Hunt — Zero-Dependency Web Server & REST API."""

from __future__ import annotations

import csv
import json
import mimetypes
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "Stage1-Tertiary-Hallucination-Hunt"
POLICIES_DIR = DATA_DIR / "policies_text"
ITEMS_PATH = DATA_DIR / "practice_items.jsonl"
LABELS_PATH = DATA_DIR / "practice_labels.csv"
WEB_DIR = ROOT / "web"

sys.path.insert(0, str(ROOT))

from engine.caimex_client import CaimexError  # noqa: E402
from engine.verifier import VerificationEngine  # noqa: E402


def _load_dotenv(env_path: Path) -> None:
    """Minimal .env loader (no python-dotenv dependency required)."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def _load_practice_dataset() -> tuple[List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
    items: List[Dict[str, Any]] = []
    labels: Dict[str, Dict[str, str]] = {}
    if ITEMS_PATH.exists():
        items = [
            json.loads(line)
            for line in ITEMS_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    if LABELS_PATH.exists():
        with LABELS_PATH.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                labels[row["claim_id"]] = row
    return items, labels


_load_dotenv(ROOT / ".env")
ENGINE = VerificationEngine(POLICIES_DIR)
PRACTICE_ITEMS, PRACTICE_LABELS = _load_practice_dataset()


def run_live_benchmark(mode: str = "local") -> Dict[str, Any]:
    """Evaluate all 20 practice items (84 claims) and return structured metrics."""
    total = 0
    verdict_ok = 0
    supported_total = 0
    ref_ok = 0
    unsupported_total = 0
    unsupported_caught = 0
    err_type_ok = 0
    by_error: Dict[str, Dict[str, int]] = {}
    item_summaries: List[Dict[str, Any]] = []
    total_latency_ms = 0
    total_tokens = 0

    for item in PRACTICE_ITEMS:
        res = ENGINE.verify_text(item["answer"], mode=mode, pre_split_claims=item["claims"])
        total_latency_ms += res["telemetry"]["latency_ms"]
        total_tokens += res["telemetry"]["total_tokens"]

        item_ok = 0
        for pred in res["claims"]:
            gt = PRACTICE_LABELS.get(pred["claim_id"])
            if not gt:
                continue
            gt_verdict = "TRUE" if gt["label"] == "supported" else "FALSE"
            gt_refs = [r.strip() for r in gt["acceptable_refs"].split(";") if r.strip()]
            gt_err = gt["error_type"].strip() or None

            total += 1
            v_match = pred["verdict"] == gt_verdict
            if v_match:
                verdict_ok += 1
                item_ok += 1

            if gt_verdict == "TRUE":
                supported_total += 1
                pred_refs = set(pred["acceptable_refs"])
                if pred["clause_id"]:
                    pred_refs.add(pred["clause_id"])
                if pred["amendment_id"]:
                    pred_refs.add(pred["amendment_id"])
                if v_match and bool(pred_refs & set(gt_refs)):
                    ref_ok += 1
            else:
                unsupported_total += 1
                bucket = by_error.setdefault(gt_err or "other", {"caught": 0, "total": 0})
                bucket["total"] += 1
                if v_match:
                    unsupported_caught += 1
                    bucket["caught"] += 1
                    if pred["error_type"] == gt_err:
                        err_type_ok += 1

        item_summaries.append({
            "item_id": item["item_id"],
            "question": item["question"],
            "correct": item_ok,
            "total": len(res["claims"]),
        })

    return {
        "mode": mode,
        "items_count": len(PRACTICE_ITEMS),
        "total_claims": total,
        "verdict_correct": verdict_ok,
        "verdict_accuracy_pct": round(100.0 * verdict_ok / max(total, 1), 1),
        "supported_ref_correct": ref_ok,
        "supported_total": supported_total,
        "supported_ref_pct": round(100.0 * ref_ok / max(supported_total, 1), 1),
        "unsupported_caught": unsupported_caught,
        "unsupported_total": unsupported_total,
        "unsupported_caught_pct": round(100.0 * unsupported_caught / max(unsupported_total, 1), 1),
        "error_type_exact": err_type_ok,
        "by_error_type": by_error,
        "total_latency_ms": total_latency_ms,
        "total_tokens": total_tokens,
        "items": item_summaries,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "MopaneHallucinationHunt/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Compact access log
        sys.stderr.write(f"[HTTP] {self.address_string()} - {format % args}\n")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 2_000_000))
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        target = (WEB_DIR / clean).resolve()
        if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "caimex": ENGINE.caimex_config.public_dict(),
                "corpus": {
                    "policies": len(ENGINE.store.policies_meta),
                    "clauses": len(ENGINE.store.clauses),
                    "amendments": len(ENGINE.store.amendments),
                },
            })
            return

        if path == "/api/policies":
            query = (qs.get("q") or [""])[0].strip()
            if query:
                hits = ENGINE.store.search(query, top_k=15, statements_only=False)
                clauses_out = [
                    {**c.to_dict(), "score": round(score, 3)}
                    for c, score in hits
                    if score > 0
                ]
            else:
                clauses_out = [
                    c.to_dict()
                    for c in sorted(
                        ENGINE.store.clauses.values(),
                        key=lambda x: (x.policy_number, [int(p) for p in x.clause_id.split(".")]),
                    )
                    if c.section_kind == "statement"
                ]
            self._send_json({
                "summary": ENGINE.store.summary(),
                "clauses": clauses_out,
            })
            return

        if path == "/api/practice":
            enriched = []
            for it in PRACTICE_ITEMS:
                claims_with_gt = []
                for c in it["claims"]:
                    gt = PRACTICE_LABELS.get(c["claim_id"], {})
                    claims_with_gt.append({
                        **c,
                        "gt_label": "TRUE" if gt.get("label") == "supported" else "FALSE",
                        "gt_refs": gt.get("acceptable_refs", ""),
                        "gt_error_type": gt.get("error_type", ""),
                    })
                enriched.append({
                    "item_id": it["item_id"],
                    "question": it["question"],
                    "answer": it["answer"],
                    "claims": claims_with_gt,
                })
            self._send_json({"items": enriched})
            return

        if path == "/api/config":
            self._send_json(ENGINE.caimex_config.public_dict())
            return

        # Serve frontend
        if path in {"/", "/index.html", "/styles.css", "/app.js"}:
            self._serve_static("index.html" if path == "/" else path)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"Invalid JSON: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/verify":
            text = str(body.get("text") or "").strip()
            mode = str(body.get("mode") or "auto").strip().lower()
            if mode not in {"auto", "caimex", "local"}:
                mode = "auto"
            if not text:
                self._send_json({"error": "Please enter a sentence or answer to verify."}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                result = ENGINE.verify_text(text=text, mode=mode)
                self._send_json(result)
            except CaimexError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
            return

        if path == "/api/config":
            updated = ENGINE.update_caimex_config(
                api_key=body.get("api_key"),
                base_url=body.get("base_url"),
                model=body.get("model"),
            )
            self._send_json(updated)
            return

        if path == "/api/config/test":
            res = ENGINE.caimex_client.test_connection()
            self._send_json(res, status=HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/benchmark":
            mode = str(body.get("mode") or "local").strip().lower()
            if mode not in {"auto", "caimex", "local"}:
                mode = "local"
            try:
                report = run_live_benchmark(mode=mode)
                self._send_json(report)
            except CaimexError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def main() -> None:
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    caimex_state = (
        f"CAIMEX enabled ({ENGINE.caimex_config.model} @ {ENGINE.caimex_config.base_url})"
        if ENGINE.caimex_config.is_configured
        else "Local deterministic mode (set CAIMEX_API_KEY in .env or UI Settings for CAIMEX AI)"
    )
    print(f"Mopane University Hallucination Hunt running at http://{host}:{port}")
    print(f"Loaded {len(ENGINE.store.policies_meta)} policies, {len(ENGINE.store.clauses)} sections, {len(ENGINE.store.amendments)} Senate amendments.")
    print(f"AI Engine: {caimex_state}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
