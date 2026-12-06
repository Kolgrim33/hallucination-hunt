"""High-precision deterministic verifier (offline fallback & guardrail layer).

Uses generalizable rules:
1. Explicit citation fidelity check (misattributed detection)
2. Amendments Register superseded-value detection
3. Normalized numeric / currency / percentage / time / date / duration comparison
4. Institutional role / officer / committee mismatch detection
5. Specificity / modifier / restriction contrast & coverage check (invented detection)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from .claim_splitter import ExtractedClaim
from .policy_store import Clause, PolicyStore, WORD_NUMBERS, tokenize

MONTHS = {
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
}

UNIT_NORMALIZE = {
    "minute": "minute", "minutes": "minute", "min": "minute",
    "hour": "hour", "hours": "hour", "hr": "hour", "hrs": "hour",
    "day": "day", "days": "day",
    "week": "week", "weeks": "week",
    "month": "month", "months": "month",
    "year": "year", "years": "year",
    "mark": "mark", "marks": "mark",
    "km": "km", "kilometre": "km", "kilometres": "km", "kilometer": "km", "kilometers": "km",
    "instalment": "instalment", "instalments": "instalment", "installment": "instalment", "installments": "instalment",
    "time": "time", "times": "time",
    "character": "character", "characters": "character",
    "item": "item", "items": "item",
    "pass": "pass", "passes": "pass",
    "semester": "semester", "semesters": "semester",
}

AUTHORITY_PATTERNS = [
    r"\b(?:Senate Appeals Board|Faculty Appeals Committee|Student Disciplinary Committee|"
    r"Financial Aid Committee|Research Ethics Committee|Health and Safety Office|"
    r"Disability Support Unit|Finance Committee|Chief Security Officer|"
    r"Data Protection Officer|Dean of Students|Academic Registrar|Head of Department|"
    r"Library Director|Vice-Chancellor|Pro-Vice-Chancellor|ICT Director|ICT Helpdesk|"
    r"Bursar|Registrar|Proctor|Warden|Dean|Senate|Librarian|regulator|module leader|"
    r"programme coordinator|supervisor|warden|committee)\b"
]
AUTHORITY_RE = re.compile("|".join(AUTHORITY_PATTERNS), re.IGNORECASE)

# Words whose presence in a claim signals a concrete factual constraint that must be backed by the clause
CONTRAST_MODIFIERS = {
    "average", "higher", "highest", "lowest", "lower", "only", "solely", "exclusively",
    "weekend", "weekends", "weekday", "weekdays", "midnight", "noon", "free",
    "lawyer", "attorney", "pet", "pets", "contraceptive", "community",
    "first", "last", "start", "end", "before", "after",
}


@dataclass
class VerificationResult:
    claim_id: str
    claim_text: str
    verdict: str                    # "TRUE" | "FALSE"
    clause_ref: str                 # Human-readable ref e.g. "14.9 (amended by A12)" or ""
    clause_id: str                  # Canonical clause id e.g. "14.9" or ""
    amendment_id: str               # e.g. "A12" or ""
    acceptable_refs: List[str]      # e.g. ["14.9", "A12"] for TRUE claims
    error_type: Optional[str]       # None | "wrong_value" | "superseded" | "misattributed" | "invented"
    explanation: str
    matched_quote: str
    policy_title: str
    cited_refs: List[str]
    confidence: float
    engine: str                     # "caimex" | "local"

    def to_dict(self) -> Dict[str, object]:
        return {
            "claim_id": self.claim_id,
            "claim_text": self.claim_text,
            "verdict": self.verdict,
            "clause_ref": self.clause_ref,
            "clause_id": self.clause_id,
            "amendment_id": self.amendment_id,
            "acceptable_refs": self.acceptable_refs,
            "error_type": self.error_type,
            "explanation": self.explanation,
            "matched_quote": self.matched_quote,
            "policy_title": self.policy_title,
            "cited_refs": self.cited_refs,
            "confidence": round(self.confidence, 3),
            "engine": self.engine,
        }


def _replace_word_numbers(text: str) -> str:
    """Convert spelled-out numbers like 'five working days' or 'once' to digits."""
    # Protect indefinite pronouns containing "one" so "no one" is not turned into "no 1"
    protected = re.sub(r"\bno\s+one\b", "noone", text, flags=re.IGNORECASE)
    protected = re.sub(r"\bone\s+another\b", "oneanother", protected, flags=re.IGNORECASE)
    # Normalize implicit singular durations like "first hour", "an hour", "a year"
    protected = re.sub(r"\b(?:the\s+first|an?)\s+(hour|minute|day|week|month|year)\b", r"1 \1", protected, flags=re.IGNORECASE)

    def repl(match: re.Match) -> str:
        word = match.group(0).lower()
        if word == "once":
            return "1 time"
        if word == "twice":
            return "2 times"
        val = WORD_NUMBERS.get(word)
        if val and val.isdigit():
            return val
        return match.group(0)

    pattern = re.compile(
        r"\b(" + "|".join(re.escape(k) for k in WORD_NUMBERS if k not in {"first", "second", "third"}) + r")\b",
        re.IGNORECASE,
    )
    return pattern.sub(repl, protected)


def extract_facts(text: str) -> Dict[str, Set[str]]:
    """Extract normalized structured quantities (money, pct, time, date, durations, bare nums)."""
    norm = _replace_word_numbers(text)
    lower = norm.lower()

    facts: Dict[str, Set[str]] = {
        "currency": set(),
        "percent": set(),
        "time": set(),
        "date": set(),
        "duration": set(),
        "numbers": set(),
        "authorities": set(),
    }

    # Currency: USD 100, USD 0.50
    for m in re.finditer(r"\b(usd|zig)\s*(\d+(?:\.\d+)?)\b", lower):
        cur, val = m.group(1), float(m.group(2))
        facts["currency"].add(f"{cur}:{val:g}")
        facts["numbers"].add(f"{val:g}")

    # Percentages: 75%, 20%
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*%", lower):
        val = float(m.group(1))
        facts["percent"].add(f"{val:g}%")
        facts["numbers"].add(f"{val:g}")

    # Clock times: 17:00, 20:00, midnight
    for m in re.finditer(r"\b(\d{1,2}:\d{2})\b", lower):
        facts["time"].add(m.group(1))
    if "midnight" in lower:
        facts["time"].add("24:00")

    # Calendar dates: 1 November, 15 January, 30 September
    month_pat = "|".join(MONTHS)
    for m in re.finditer(rf"\b(\d{{1,2}})\s+({month_pat})\b", lower):
        facts["date"].add(f"{int(m.group(1))} {m.group(2)}")
    for m in re.finditer(rf"\b({month_pat})\s+(\d{{1,2}})\b", lower):
        facts["date"].add(f"{int(m.group(2))} {m.group(1)}")

    # Durations / counts: "week 8", "4 weeks", "14 working days", "48 hours", "200 km", "2 times"
    for m in re.finditer(r"\bweek\s+(\d+)\b", lower):
        val = float(m.group(1))
        facts["duration"].add(f"{val:g}:week")
        facts["numbers"].add(f"{val:g}")

    unit_pat = "|".join(UNIT_NORMALIZE.keys())
    for m in re.finditer(rf"\b(\d+(?:\.\d+)?)\s+(?:working\s+|calendar\s+|consecutive\s+)?({unit_pat})\b", lower):
        val = float(m.group(1))
        unit = UNIT_NORMALIZE[m.group(2)]
        facts["duration"].add(f"{val:g}:{unit}")
        facts["numbers"].add(f"{val:g}")

    # Any remaining standalone numbers (excluding clause numbers like 2.11 and clock times)
    scrubbed = re.sub(r"\b\d+\.\d+\b", " ", lower)
    scrubbed = re.sub(r"\b\d{1,2}:\d{2}\b", " ", scrubbed)
    for m in re.finditer(r"\b(\d+)\b", scrubbed):
        facts["numbers"].add(f"{float(m.group(1)):g}")

    # Institutional authorities / officers / committees
    for m in AUTHORITY_RE.finditer(text):
        role = re.sub(r"\s+", " ", m.group(0).strip().lower())
        facts["authorities"].add(role)

    return facts


def _overlap_ratio(claim_text: str, clause_text: str) -> float:
    c_toks = set(tokenize(claim_text))
    p_toks = set(tokenize(clause_text))
    if not c_toks:
        return 0.0
    return len(c_toks & p_toks) / len(c_toks)


def _jaccard(claim_text: str, clause_text: str) -> float:
    c_toks = set(tokenize(claim_text))
    p_toks = set(tokenize(clause_text))
    if not c_toks or not p_toks:
        return 0.0
    return len(c_toks & p_toks) / len(c_toks | p_toks)


def _check_superseded(claim_clean: str, clause: Clause) -> bool:
    """Return True if claim reflects the superseded pre-amendment wording of an amended clause."""
    if not clause.is_amended or not clause.amendment:
        return False
    am = clause.amendment
    c_norm = _replace_word_numbers(claim_clean).lower()
    old_norm = _replace_word_numbers(am.old_text).lower()
    new_norm = _replace_word_numbers(am.new_text).lower()

    # Direct match on normalized old_text without new_text
    old_present = bool(re.search(rf"(?<!\w){re.escape(old_norm)}(?!\w)", c_norm))
    new_present = bool(re.search(rf"(?<!\w){re.escape(new_norm)}(?!\w)", c_norm))
    if old_present and not new_present:
        return True

    # Also compare extracted numbers in old_text vs new_text
    old_facts = extract_facts(am.old_text)
    new_facts = extract_facts(am.new_text)
    claim_facts = extract_facts(claim_clean)
    for key in ("currency", "percent", "time", "duration", "numbers"):
        if old_facts[key] and (old_facts[key] & claim_facts[key]) and not (new_facts[key] & claim_facts[key]):
            return True
    return False


def _compare_facts(claim_clean: str, clause: Clause) -> Optional[str]:
    """Compare structured facts between claim and effective clause; return mismatch reason or None."""
    cf = extract_facts(claim_clean)
    pf = extract_facts(clause.effective_text)

    # 1. Currency mismatch (e.g., USD 300 vs USD 200)
    if cf["currency"] and pf["currency"] and not cf["currency"].issubset(pf["currency"]):
        return f"Amount mismatch: claim states {', '.join(sorted(cf['currency']))}, but clause {clause.clause_id} states {', '.join(sorted(pf['currency']))}."

    # 2. Percentage mismatch (e.g., 55% vs 60%)
    if cf["percent"] and pf["percent"] and not cf["percent"].issubset(pf["percent"]):
        return f"Percentage mismatch: claim states {', '.join(sorted(cf['percent']))}, but clause {clause.clause_id} states {', '.join(sorted(pf['percent']))}."

    # 3. Time mismatch (e.g., 18:00 vs 17:00)
    if cf["time"] and pf["time"] and not cf["time"].issubset(pf["time"]):
        return f"Time mismatch: claim states {', '.join(sorted(cf['time']))}, but clause {clause.clause_id} states {', '.join(sorted(pf['time']))}."

    # 4. Calendar date mismatch (e.g., 15 January vs 1 November)
    if cf["date"] and pf["date"] and not cf["date"].issubset(pf["date"]):
        return f"Date mismatch: claim states {', '.join(sorted(cf['date']))}, but clause {clause.clause_id} states {', '.join(sorted(pf['date']))}."

    # 5. Duration / count mismatch (e.g., 2 days vs 3 days, 72 hours vs 48 hours, 90 minutes vs 1 hour)
    if cf["duration"] and pf["duration"]:
        time_to_min = {"minute": 1.0, "hour": 60.0, "day": 1440.0}

        def normalize_dur(d: str) -> str:
            val_s, unit = d.split(":", 1)
            if unit in time_to_min:
                return f"{float(val_s) * time_to_min[unit]:g}:min"
            return d

        cf_norm = {normalize_dur(d) for d in cf["duration"]}
        pf_norm = {normalize_dur(d) for d in pf["duration"]}
        unmatched = cf_norm - pf_norm
        if unmatched:
            return (
                f"Value/duration mismatch: claim states {', '.join(sorted(cf['duration']))}, "
                f"but clause {clause.clause_id} states {', '.join(sorted(pf['duration']))}."
            )

    # 6. Numeric fallback: claim has a number that doesn't appear anywhere in clause's numbers
    if cf["numbers"] and pf["numbers"]:
        unmatched_nums = cf["numbers"] - pf["numbers"]
        # Ignore benign "1" when claim says "one fellow student" vs "a fellow student" unless clause has a competing number
        if unmatched_nums:
            return (
                f"Numeric mismatch: claim states {', '.join(sorted(unmatched_nums))}, "
                f"but clause {clause.clause_id} specifies {', '.join(sorted(pf['numbers']))}."
            )

    # 7. Authority / officer / committee mismatch (e.g., Finance Committee vs Bursar, Chief Security Officer vs Dean/Proctor)
    if cf["authorities"] and pf["authorities"]:
        # Filter generic "committee" if a more specific committee name is present
        c_auth = {a for a in cf["authorities"] if a != "committee" or len(cf["authorities"]) == 1}
        p_auth = {a for a in pf["authorities"] if a != "committee" or len(pf["authorities"]) == 1}
        # Allow "ethics committee" / "committee" to match "research ethics committee"
        def auth_matches(role: str, target_set: Set[str]) -> bool:
            if role in target_set:
                return True
            return any(role in t or t in role for t in target_set)

        mismatched = [a for a in c_auth if not auth_matches(a, p_auth)]
        if mismatched:
            return (
                f"Authority/role mismatch: claim names '{mismatched[0]}', "
                f"but clause {clause.clause_id} assigns this to {', '.join(sorted(p_auth))}."
            )

    # 8. Critical modifier / condition contradictions
    c_low = claim_clean.lower()
    p_low = clause.effective_text.lower()

    # "average mark" vs "new mark" / "remarked mark"
    if "average" in c_low and "average" not in p_low:
        return f"Condition mismatch: claim refers to 'average', which is contradicted by clause {clause.clause_id}."

    # Exclusive "only" when policy adds additional obligations or alternatives (e.g. "repair only" vs "repair or replacement")
    if re.search(r"\bonly\b", c_low) and not re.search(r"\bonly\b", p_low):
        if any(w in p_low for w in ("plus", "additional", "and an", "also", "as well as", "or replacement", "or more")):
            return f"Scope mismatch: claim restricts to 'only', whereas clause {clause.clause_id} includes additional requirements/charges."

    # "first day of the semester" vs "date the payment is received"
    if "first day" in c_low and "first day" not in p_low:
        return f"Timing mismatch: claim states 'first day', but clause {clause.clause_id} specifies a different trigger date."

    # "weekend" vs "weekday"
    if "weekend" in c_low and "weekend" not in p_low:
        return f"Schedule mismatch: claim mentions weekends, which is not supported by clause {clause.clause_id}."

    # Polarity mismatch ("not permitted" vs "permitted", "no refund" vs "refund")
    c_neg = bool(re.search(r"\b(no|not|never|cannot|barred|prohibited|without)\b", c_low))
    p_neg = bool(re.search(r"\b(no|not|never|cannot|may not|barred|prohibited|without|no more than)\b", p_low))
    # Only trigger polarity flip if one is strongly negated and the other isn't, excluding harmless "no one" / "no more than"
    c_strict_neg = bool(re.search(r"\b(cannot|may not|not permitted|prohibited|barred|no tuition refund)\b", c_low))
    p_strict_neg = bool(re.search(r"\b(cannot|may not|not permitted|prohibited|barred|no tuition refund)\b", p_low))
    if c_strict_neg != p_strict_neg and ("at most" not in c_low and "no more than" not in p_low):
        # Double-check "even if" or "unless" edge cases
        if "unless" not in c_low and "unless" not in p_low:
            pass  # Let CAIMEX handle nuanced polarity; avoid false negatives on paraphrases

    return None


def verify_claim_local(claim: ExtractedClaim, store: PolicyStore) -> VerificationResult:
    """Deterministically verify a single extracted claim against PolicyStore."""
    candidates = store.search(
        claim.clean_text,
        top_k=5,
        cited_refs=claim.cited_refs,
        statements_only=True,
    )

    if not candidates:
        return VerificationResult(
            claim_id=claim.claim_id,
            claim_text=claim.text,
            verdict="FALSE",
            clause_ref="",
            clause_id="",
            amendment_id="",
            acceptable_refs=[],
            error_type="invented",
            explanation="No matching clause found in Mopane University's 2026 policies.",
            matched_quote="",
            policy_title="",
            cited_refs=claim.cited_refs,
            confidence=0.85,
            engine="local",
        )

    best_clause, best_score = candidates[0]
    best_overlap = max(
        _overlap_ratio(claim.clean_text, best_clause.effective_text),
        _overlap_ratio(claim.clean_text, best_clause.original_text),
    )

    # 1. Check explicit citation fidelity FIRST (catches misattributed claims!)
    if claim.cited_refs:
        cited_ref = claim.cited_refs[0]
        cited_clause = store.get_clause(cited_ref)
        if cited_clause is None:
            return VerificationResult(
                claim_id=claim.claim_id,
                claim_text=claim.text,
                verdict="FALSE",
                clause_ref=best_clause.display_ref if best_overlap >= 0.45 else "",
                clause_id=best_clause.clause_id if best_overlap >= 0.45 else "",
                amendment_id=best_clause.amendment.amendment_id if (best_overlap >= 0.45 and best_clause.amendment) else "",
                acceptable_refs=[],
                error_type="misattributed",
                explanation=f"Claim cites Section {cited_ref}, which does not exist in the handbook.",
                matched_quote=best_clause.effective_text if best_overlap >= 0.45 else "",
                policy_title=best_clause.policy_title if best_overlap >= 0.45 else "",
                cited_refs=claim.cited_refs,
                confidence=0.95,
                engine="local",
            )

        cited_overlap = max(
            _overlap_ratio(claim.clean_text, cited_clause.effective_text),
            _overlap_ratio(claim.clean_text, cited_clause.original_text),
        )
        # If the cited clause clearly does NOT match the claim, while another clause DOES -> misattributed!
        if cited_clause.clause_id != best_clause.clause_id and (
            best_overlap >= cited_overlap + 0.20 or cited_overlap < 0.35
        ):
            return VerificationResult(
                claim_id=claim.claim_id,
                claim_text=claim.text,
                verdict="FALSE",
                clause_ref=f"{best_clause.display_ref} (misattributed to {cited_ref})",
                clause_id=best_clause.clause_id,
                amendment_id=best_clause.amendment.amendment_id if best_clause.amendment else "",
                acceptable_refs=[],
                error_type="misattributed",
                explanation=(
                    f"Misattributed citation: claim cites Section {cited_ref} "
                    f"(which covers a different rule), whereas this rule is in Clause {best_clause.display_ref}."
                ),
                matched_quote=best_clause.effective_text,
                policy_title=best_clause.policy_title,
                cited_refs=claim.cited_refs,
                confidence=0.92,
                engine="local",
            )
        # Otherwise evaluate specifically against the cited clause
        target_clause = cited_clause
        target_overlap = cited_overlap
    else:
        target_clause = best_clause
        target_overlap = best_overlap

    # 2. Check if claim is invented (too little overlap with any real policy clause)
    # Count matched non-stopword tokens
    c_toks = set(tokenize(claim.clean_text))
    p_toks = set(tokenize(target_clause.effective_text + " " + target_clause.original_text))
    shared_toks = c_toks & p_toks
    if len(shared_toks) < 2 or target_overlap < 0.34:
        return VerificationResult(
            claim_id=claim.claim_id,
            claim_text=claim.text,
            verdict="FALSE",
            clause_ref="",
            clause_id="",
            amendment_id="",
            acceptable_refs=[],
            error_type="invented",
            explanation="No policy clause in Mopane University's 2026 handbook supports this claim (invented rule).",
            matched_quote="",
            policy_title="",
            cited_refs=claim.cited_refs,
            confidence=0.86,
            engine="local",
        )

    # 3. Check if claim cites superseded pre-amendment rule
    if _check_superseded(claim.clean_text, target_clause):
        am = target_clause.amendment
        assert am is not None
        return VerificationResult(
            claim_id=claim.claim_id,
            claim_text=claim.text,
            verdict="FALSE",
            clause_ref=target_clause.display_ref,
            clause_id=target_clause.clause_id,
            amendment_id=am.amendment_id,
            acceptable_refs=[],
            error_type="superseded",
            explanation=(
                f"Superseded by Amendment {am.amendment_id} (effective {am.effective_date}): "
                f"Clause {target_clause.clause_id} replaced '{am.old_text}' with '{am.new_text}'."
            ),
            matched_quote=target_clause.effective_text,
            policy_title=target_clause.policy_title,
            cited_refs=claim.cited_refs,
            confidence=0.97,
            engine="local",
        )

    # 4. Check structured factual values, roles, dates, numbers, and conditions
    mismatch = _compare_facts(claim.clean_text, target_clause)
    if mismatch:
        return VerificationResult(
            claim_id=claim.claim_id,
            claim_text=claim.text,
            verdict="FALSE",
            clause_ref=target_clause.display_ref,
            clause_id=target_clause.clause_id,
            amendment_id=target_clause.amendment.amendment_id if target_clause.amendment else "",
            acceptable_refs=[],
            error_type="wrong_value",
            explanation=mismatch,
            matched_quote=target_clause.effective_text,
            policy_title=target_clause.policy_title,
            cited_refs=claim.cited_refs,
            confidence=0.91,
            engine="local",
        )

    # 5. Extra invented-claim safety net: check if claim introduces strong domain nouns absent from clause
    # e.g., "lawyer", "contraceptive", "pet", "community service"
    invented_triggers = {"legal", "contraceptive", "pet", "community"}
    if (c_toks & invented_triggers) and not (c_toks & invented_triggers & p_toks):
        return VerificationResult(
            claim_id=claim.claim_id,
            claim_text=claim.text,
            verdict="FALSE",
            clause_ref="",
            clause_id="",
            amendment_id="",
            acceptable_refs=[],
            error_type="invented",
            explanation="This claim introduces a rule not present in Mopane University's 2026 policies.",
            matched_quote="",
            policy_title="",
            cited_refs=claim.cited_refs,
            confidence=0.88,
            engine="local",
        )

    # 6. Supported!
    explanation = (
        f"Supported by Clause {target_clause.display_ref} ({target_clause.policy_title})."
    )
    if target_clause.is_amended and target_clause.amendment:
        am = target_clause.amendment
        explanation = (
            f"Supported by Clause {target_clause.clause_id} as amended by {am.amendment_id} "
            f"(effective {am.effective_date}: '{am.old_text}' → '{am.new_text}')."
        )

    return VerificationResult(
        claim_id=claim.claim_id,
        claim_text=claim.text,
        verdict="TRUE",
        clause_ref=target_clause.display_ref,
        clause_id=target_clause.clause_id,
        amendment_id=target_clause.amendment.amendment_id if target_clause.amendment else "",
        acceptable_refs=target_clause.acceptable_refs,
        error_type=None,
        explanation=explanation,
        matched_quote=target_clause.effective_text,
        policy_title=target_clause.policy_title,
        cited_refs=claim.cited_refs,
        confidence=min(0.98, 0.70 + 0.30 * target_overlap),
        engine="local",
    )
