#!/usr/bin/env python3
"""Benchmark the Hallucination Hunt verifier against the 20 practice items (84 claims)."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import VerificationEngine, split_claims  # noqa: E402

DATA_DIR = ROOT / "data" / "Stage1-Tertiary-Hallucination-Hunt"
POLICIES_DIR = DATA_DIR / "policies_text"
ITEMS_PATH = DATA_DIR / "practice_items.jsonl"
LABELS_PATH = DATA_DIR / "practice_labels.csv"


def run_benchmark(mode: str = "local", verbose: bool = True) -> dict:
    engine = VerificationEngine(POLICIES_DIR)
    items = [json.loads(line) for line in ITEMS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    with LABELS_PATH.open(encoding="utf-8") as fh:
        labels = {row["claim_id"]: row for row in csv.DictReader(fh)}

    # 1. Evaluate claim splitter vs ground truth
    split_exact = 0
    for it in items:
        got = [c.text for c in split_claims(it["answer"])]
        exp = [c["text"] for c in it["claims"]]
        if got == exp:
            split_exact += 1
        elif verbose:
            print(f"[SPLIT DIFF] {it['item_id']}: got {len(got)} vs expected {len(exp)}")

    # 2. Evaluate retrieval Recall@1 and Recall@5 on supported claims
    ret_top1 = 0
    ret_top5 = 0
    ret_total = 0

    # 3. Evaluate verification accuracy
    total_claims = 0
    verdict_correct = 0
    ref_correct = 0
    supported_total = 0
    error_type_correct = 0
    unsupported_total = 0
    mistakes = []
    by_error_type = Counter()
    by_error_type_ok = Counter()

    for it in items:
        res = engine.verify_text(it["answer"], mode=mode, pre_split_claims=it["claims"])
        for pred in res["claims"]:
            cid = pred["claim_id"]
            gt = labels[cid]
            gt_verdict = "TRUE" if gt["label"] == "supported" else "FALSE"
            gt_refs = [r.strip() for r in gt["acceptable_refs"].split(";") if r.strip()]
            gt_err = gt["error_type"].strip() or None

            total_claims += 1
            v_ok = pred["verdict"] == gt_verdict
            if v_ok:
                verdict_correct += 1

            if gt_verdict == "TRUE":
                supported_total += 1
                ret_total += 1
                cands = engine.store.search(pred["claim_text"], top_k=5, statements_only=True)
                cand_refs_top1 = set(cands[0][0].acceptable_refs) if cands else set()
                cand_refs_top5 = {r for c, _ in cands for r in c.acceptable_refs}
                if set(gt_refs) & cand_refs_top1:
                    ret_top1 += 1
                if set(gt_refs) & cand_refs_top5:
                    ret_top5 += 1

                pred_refs = set(pred["acceptable_refs"])
                if pred["clause_id"]:
                    pred_refs.add(pred["clause_id"])
                if pred["amendment_id"]:
                    pred_refs.add(pred["amendment_id"])
                r_ok = v_ok and bool(pred_refs & set(gt_refs))
                if r_ok:
                    ref_correct += 1
                elif verbose:
                    mistakes.append((cid, gt_verdict, gt_refs, gt_err, pred))
            else:
                unsupported_total += 1
                by_error_type[gt_err] += 1
                if v_ok:
                    by_error_type_ok[gt_err] += 1
                    if pred["error_type"] == gt_err:
                        error_type_correct += 1
                elif verbose:
                    mistakes.append((cid, gt_verdict, gt_refs, gt_err, pred))

    summary = {
        "mode": mode,
        "items": len(items),
        "total_claims": total_claims,
        "splitter_exact_items": f"{split_exact}/{len(items)}",
        "retrieval_top1": f"{ret_top1}/{ret_total} ({100*ret_top1/max(ret_total,1):.1f}%)",
        "retrieval_top5": f"{ret_top5}/{ret_total} ({100*ret_top5/max(ret_total,1):.1f}%)",
        "verdict_accuracy": f"{verdict_correct}/{total_claims} ({100*verdict_correct/max(total_claims,1):.1f}%)",
        "supported_with_valid_ref": f"{ref_correct}/{supported_total} ({100*ref_correct/max(supported_total,1):.1f}%)",
        "unsupported_caught": f"{sum(by_error_type_ok.values())}/{unsupported_total} ({100*sum(by_error_type_ok.values())/max(unsupported_total,1):.1f}%)",
        "error_type_exact": f"{error_type_correct}/{unsupported_total} ({100*error_type_correct/max(unsupported_total,1):.1f}%)",
        "by_error_type": {
            k: f"{by_error_type_ok[k]}/{by_error_type[k]}" for k in sorted(by_error_type)
        },
        "mistake_count": len(mistakes),
    }

    if verbose:
        print("=" * 68)
        print(f"HALLUCINATION HUNT BENCHMARK ({mode.upper()} MODE)")
        print("=" * 68)
        for k, v in summary.items():
            print(f"  {k:28s}: {v}")
        if mistakes:
            print("\n--- MISTAKES ---")
            for cid, gtv, gtr, gte, pred in mistakes:
                print(
                    f"  [{cid}] GT={gtv} refs={gtr} err={gte} | "
                    f"PRED={pred['verdict']} ref={pred['clause_ref']!r} err={pred['error_type']} | "
                    f"{pred['claim_text']}"
                )
                print(f"       reason: {pred['explanation']}")
                if pred["matched_quote"]:
                    print(f"       quote : {pred['matched_quote']}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark Hallucination Hunt engine on practice set.")
    parser.add_argument("--mode", choices=["local", "caimex", "auto"], default="local")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    run_benchmark(mode=args.mode, verbose=not args.quiet)
