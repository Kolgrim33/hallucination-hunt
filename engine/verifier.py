"""Main Hybrid Verification Engine: BM25 Retrieval + Amendments Compiler + CAIMEX Batched Verification."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .caimex_client import CaimexClient, CaimexConfig, CaimexError
from .claim_splitter import ExtractedClaim, extract_citations, split_claims, strip_citations
from .local_verifier import VerificationResult, verify_claim_local
from .policy_store import Clause, PolicyStore


class VerificationEngine:
    """End-to-end hallucination checker for Mopane University policies."""

    def __init__(self, policies_dir: Path | str, caimex_config: Optional[CaimexConfig] = None):
        self.store = PolicyStore(policies_dir)
        self.caimex_config = caimex_config or CaimexConfig.from_env()
        self.caimex_client = CaimexClient(self.caimex_config)

    def update_caimex_config(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        if api_key is not None:
            self.caimex_config.api_key = api_key.strip()
        if base_url is not None and base_url.strip():
            self.caimex_config.base_url = base_url.strip().rstrip("/")
        if model is not None and model.strip():
            self.caimex_config.model = model.strip()
        self.caimex_client = CaimexClient(self.caimex_config)
        return self.caimex_config.public_dict()

    def _build_claim_packet(self, claim: ExtractedClaim, top_k: int = 5) -> Dict[str, Any]:
        candidates = self.store.search(
            claim.clean_text,
            top_k=top_k,
            cited_refs=claim.cited_refs,
            statements_only=False,
        )
        candidate_dicts: List[Dict[str, Any]] = []
        for clause, score in candidates:
            entry: Dict[str, Any] = {
                "clause_id": clause.clause_id,
                "policy": clause.policy_title,
                "effective_text": clause.effective_text,
            }
            if clause.is_amended and clause.amendment:
                entry["amendment_id"] = clause.amendment.amendment_id
                entry["amendment_effective_date"] = clause.amendment.effective_date
                entry["superseded_original_text"] = clause.original_text
                entry["amendment_change"] = f"'{clause.amendment.old_text}' -> '{clause.amendment.new_text}'"
            candidate_dicts.append(entry)

        cited_clauses: List[Dict[str, Any]] = []
        for ref in claim.cited_refs:
            c = self.store.get_clause(ref)
            if c:
                cited_clauses.append({
                    "cited_ref": ref,
                    "clause_id": c.clause_id,
                    "policy": c.policy_title,
                    "effective_text": c.effective_text,
                    "is_amended": c.is_amended,
                })
            else:
                cited_clauses.append({
                    "cited_ref": ref,
                    "exists": False,
                })

        return {
            "claim_id": claim.claim_id,
            "claim_text": claim.text,
            "cited_refs": claim.cited_refs,
            "cited_clauses": cited_clauses,
            "candidate_clauses": candidate_dicts,
        }

    def _post_validate_caimex_result(
        self,
        claim: ExtractedClaim,
        raw: Dict[str, Any],
    ) -> VerificationResult:
        """Apply deterministic guardrails to CAIMEX output so clause refs never hallucinate."""
        verdict = str(raw.get("verdict", "FALSE")).strip().upper()
        if verdict not in {"TRUE", "FALSE"}:
            verdict = "FALSE"

        raw_cid = str(raw.get("clause_id") or "").strip()
        raw_aid = str(raw.get("amendment_id") or "").strip().upper()
        raw_err = raw.get("error_type")
        explanation = str(raw.get("explanation") or "").strip()

        # Resolve clause against PolicyStore so we NEVER output a hallucinated clause number
        clause: Optional[Clause] = None
        if raw_cid:
            clause = self.store.get_clause(raw_cid)
        if clause is None and raw_aid:
            clause = self.store.get_clause(raw_aid)

        # Guardrail: if claim explicitly cites a non-existent section, it MUST be FALSE (misattributed)
        if verdict == "TRUE" and claim.cited_refs:
            cited_exists = [self.store.get_clause(r) for r in claim.cited_refs]
            if any(c is None for c in cited_exists):
                verdict = "FALSE"
                raw_err = "misattributed"
                explanation = f"Claim cites a non-existent section ({', '.join(claim.cited_refs)})."
            elif clause is not None:
                # If CAIMEX matched a DIFFERENT clause than the explicitly cited one, enforce misattributed!
                cited_ids = {c.clause_id for c in cited_exists if c is not None}
                if clause.clause_id not in cited_ids:
                    verdict = "FALSE"
                    raw_err = "misattributed"
                    explanation = (
                        f"Misattributed citation: claim cites Section {', '.join(claim.cited_refs)}, "
                        f"but the matching rule is in Clause {clause.display_ref}."
                    )

        if verdict == "TRUE":
            raw_err = None
            if clause is None:
                # Try local fallback to ground the clause reference
                local_res = verify_claim_local(claim, self.store)
                if local_res.clause_id:
                    clause = self.store.get_clause(local_res.clause_id)
            clause_id = clause.clause_id if clause else ""
            amendment_id = clause.amendment.amendment_id if (clause and clause.amendment) else ""
            clause_ref = clause.display_ref if clause else str(raw.get("clause_ref") or "")
            acceptable_refs = clause.acceptable_refs if clause else ([clause_id] if clause_id else [])
            matched_quote = clause.effective_text if clause else ""
            policy_title = clause.policy_title if clause else ""
        else:
            if raw_err not in {"wrong_value", "superseded", "misattributed", "invented"}:
                raw_err = "invented" if clause is None else "wrong_value"
            clause_id = clause.clause_id if clause else ""
            amendment_id = clause.amendment.amendment_id if (clause and clause.amendment) else ""
            if raw_err == "invented":
                clause_ref = ""
                clause_id = ""
                amendment_id = ""
                matched_quote = ""
                policy_title = ""
            elif raw_err == "misattributed" and clause and claim.cited_refs:
                clause_ref = f"{clause.display_ref} (misattributed to {', '.join(claim.cited_refs)})"
                matched_quote = clause.effective_text
                policy_title = clause.policy_title
            else:
                clause_ref = clause.display_ref if clause else str(raw.get("clause_ref") or "")
                matched_quote = clause.effective_text if clause else ""
                policy_title = clause.policy_title if clause else ""
            acceptable_refs = []

        return VerificationResult(
            claim_id=claim.claim_id,
            claim_text=claim.text,
            verdict=verdict,
            clause_ref=clause_ref,
            clause_id=clause_id,
            amendment_id=amendment_id,
            acceptable_refs=acceptable_refs,
            error_type=raw_err,
            explanation=explanation or ("Supported by policy." if verdict == "TRUE" else "Not supported by policy."),
            matched_quote=matched_quote,
            policy_title=policy_title,
            cited_refs=claim.cited_refs,
            confidence=0.95,
            engine="caimex",
        )

    def verify_text(
        self,
        text: str,
        mode: str = "auto",
        pre_split_claims: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Verify raw pasted text (or pre-split claims from practice_items.jsonl).

        Modes:
          - 'auto': Use CAIMEX if CAIMEX_API_KEY is set, else Local Deterministic Verifier
          - 'caimex': Require CAIMEX (raises CaimexError if unconfigured)
          - 'local': Run 100% locally with zero API calls
        """
        t0 = time.perf_counter()

        if pre_split_claims is not None:
            claims = [
                ExtractedClaim(
                    claim_id=c["claim_id"],
                    text=c["text"],
                    clean_text=strip_citations(c["text"]),
                    cited_refs=extract_citations(c["text"]),
                )
                for c in pre_split_claims
            ]
        else:
            claims = split_claims(text)

        if not claims:
            return {
                "claims": [],
                "summary": {"total": 0, "true_count": 0, "false_count": 0, "accuracy_hint": "No claims found."},
                "telemetry": {
                    "engine_used": "none",
                    "model": self.caimex_config.model if self.caimex_config.is_configured else "local-deterministic",
                    "latency_ms": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "full_corpus_tokens": self.store.full_corpus_estimated_tokens,
                    "tokens_saved_pct": 100.0,
                    "amendments_active": len(self.store.amendments),
                },
            }

        use_caimex = (mode == "caimex") or (mode == "auto" and self.caimex_config.is_configured)
        usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        warning: Optional[str] = None
        results: List[VerificationResult] = []
        engine_used = "local"

        if use_caimex:
            packets = [self._build_claim_packet(c, top_k=5) for c in claims]
            try:
                raw_results, usage, _api_ms = self.caimex_client.verify_claims_batch(packets)
                by_id = {str(r.get("claim_id", "")): r for r in raw_results}
                for c in claims:
                    if c.claim_id in by_id:
                        results.append(self._post_validate_caimex_result(c, by_id[c.claim_id]))
                    else:
                        # Fallback if model omitted one claim
                        results.append(verify_claim_local(c, self.store))
                engine_used = "caimex"
            except CaimexError as exc:
                if mode == "caimex":
                    raise
                warning = f"CAIMEX unavailable ({exc}); fell back to Local Deterministic Verifier."
                results = [verify_claim_local(c, self.store) for c in claims]
                engine_used = "local-fallback"
        else:
            results = [verify_claim_local(c, self.store) for c in claims]
            engine_used = "local"

        latency_ms = int((time.perf_counter() - t0) * 1000)
        true_count = sum(1 for r in results if r.verdict == "TRUE")
        false_count = len(results) - true_count
        full_tokens = self.store.full_corpus_estimated_tokens
        prompt_tokens = usage["prompt_tokens"]
        if engine_used == "caimex" and prompt_tokens > 0:
            saved_pct = max(0.0, round((1.0 - prompt_tokens / full_tokens) * 100.0, 1))
        else:
            saved_pct = 100.0 if engine_used != "caimex" else 0.0

        error_breakdown: Dict[str, int] = {}
        for r in results:
            if r.error_type:
                error_breakdown[r.error_type] = error_breakdown.get(r.error_type, 0) + 1

        return {
            "claims": [r.to_dict() for r in results],
            "summary": {
                "total": len(results),
                "true_count": true_count,
                "false_count": false_count,
                "hallucination_rate_pct": round((false_count / len(results)) * 100.0, 1),
                "error_breakdown": error_breakdown,
            },
            "telemetry": {
                "engine_used": engine_used,
                "model": self.caimex_config.model if engine_used == "caimex" else "deterministic-bm25-rules",
                "latency_ms": latency_ms,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": usage["completion_tokens"],
                "total_tokens": usage["total_tokens"],
                "full_corpus_tokens": full_tokens,
                "tokens_saved_pct": saved_pct,
                "amendments_active": len(self.store.amendments),
                "warning": warning,
            },
        }
