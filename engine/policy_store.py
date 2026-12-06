"""Policy parser, Amendments Register compiler, and BM25 clause retriever."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "do", "does", "for", "from", "had", "has", "have", "he", "her",
    "his", "how", "i", "if", "in", "into", "is", "it", "its", "may", "must",
    "of", "on", "or", "our", "out", "shall", "she", "should", "so", "such",
    "than", "that", "the", "their", "them", "there", "these", "they", "this",
    "to", "was", "we", "were", "what", "when", "where", "which", "who", "will",
    "with", "would", "you", "your", "university", "mopane", "policy", "section",
    "clause", "student", "students",
}

WORD_NUMBERS = {
    "zero": "0", "one": "1", "once": "1", "two": "2", "twice": "2",
    "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16",
    "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
    "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60",
    "seventy": "70", "eighty": "80", "ninety": "90", "hundred": "100",
    "first": "1st", "second": "2nd", "third": "3rd",
}

SYNONYM_MAP = {
    "installment": "instalment",
    "installments": "instalment",
    "instalments": "instalment",
    "kept": "retain",
    "keep": "retain",
    "retained": "retain",
    "retention": "retain",
    "footage": "record",
    "recordings": "record",
    "recording": "record",
    "barred": "prohibit",
    "banned": "prohibit",
    "prohibited": "prohibit",
    "penalties": "penalty",
    "fines": "fine",
    "offences": "offence",
    "offenses": "offence",
    "offense": "offence",
    "remark": "remark",
    "re-mark": "remark",
    "resat": "resit",
    "re-sat": "resit",
    "resit": "resit",
    "re-sit": "resit",
    "exams": "exam",
    "examination": "exam",
    "examinations": "exam",
    "withdraw": "withdrawal",
    "withdrawing": "withdrawal",
    "withdrawals": "withdrawal",
    "withdrawn": "withdrawal",
    "earns": "refund",
    "settled": "due",
    "owe": "owing",
    "owes": "owing",
    "sickness": "illness",
    "sick": "illness",
    "ill": "illness",
    "medical": "medical",
    "clinic": "clinic",
    "undergraduates": "undergraduate",
    "postgraduates": "postgraduate",
    "residents": "resident",
    "bursaries": "bursary",
    "applications": "application",
    "applicants": "applicant",
    "appeals": "appeal",
    "participants": "participant",
    "hours": "hour",
    "days": "day",
    "weeks": "week",
    "months": "month",
    "years": "year",
    "minutes": "minute",
    "marks": "mark",
    "items": "item",
    "rooms": "room",
    "pets": "pet",
    "drills": "drill",
    "injuries": "injury",
    "accidents": "accident",
    "breaches": "breach",
    "records": "record",
    "files": "file",
    "loans": "loan",
    "renewed": "renew",
    "renewals": "renew",
    "borrowed": "borrow",
    "borrowing": "borrow",
    "submissions": "submission",
    "submitted": "submit",
    "lodged": "lodge",
    "cleared": "clear",
    "removed": "clear",
    "deleted": "delete",
    "destroyed": "delete",
    "reported": "report",
    "reporting": "report",
    "notified": "notify",
    "notification": "notify",
    "approved": "approve",
    "approval": "approve",
    "closes": "close",
    "closing": "close",
    "opens": "open",
    "opening": "open",
    "lasts": "valid",
    "valid": "valid",
    "expires": "valid",
    "duration": "valid",
    "consecutive": "row",
    "row": "row",
    "lawyer": "legal",
    "attorney": "legal",
    "advocate": "legal",
    "guardian": "parent",
    "parental": "parent",
    "parents": "parent",
    "under": "below",
    "below": "below",
    "over": "above",
    "above": "above",
    "exceeding": "above",
    "more": "above",
    "less": "below",
    "lower": "lower",
    "higher": "higher",
    "weekday": "weekday",
    "weekdays": "weekday",
    "weekend": "weekend",
    "weekends": "weekend",
}


@dataclass
class Amendment:
    amendment_id: str
    policy_name: str
    clause_id: str
    effective_date: str
    old_text: str
    new_text: str
    raw_text: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "amendment_id": self.amendment_id,
            "policy_name": self.policy_name,
            "clause_id": self.clause_id,
            "effective_date": self.effective_date,
            "old_text": self.old_text,
            "new_text": self.new_text,
            "raw_text": self.raw_text,
        }


@dataclass
class Clause:
    clause_id: str
    policy_number: int
    policy_code: str
    policy_title: str
    policy_owner: str
    section_kind: str  # "statement" | "purpose" | "scope" | "definitions" | "responsibilities" | "review"
    original_text: str
    effective_text: str
    amendment: Optional[Amendment] = None
    tokens: List[str] = field(default_factory=list, repr=False)
    token_counts: Counter = field(default_factory=Counter, repr=False)

    @property
    def is_amended(self) -> bool:
        return self.amendment is not None

    @property
    def display_ref(self) -> str:
        if self.amendment:
            return f"{self.clause_id} (amended by {self.amendment.amendment_id})"
        return self.clause_id

    @property
    def acceptable_refs(self) -> List[str]:
        if self.amendment:
            return [self.clause_id, self.amendment.amendment_id]
        return [self.clause_id]

    def to_dict(self) -> Dict[str, object]:
        return {
            "clause_id": self.clause_id,
            "policy_number": self.policy_number,
            "policy_code": self.policy_code,
            "policy_title": self.policy_title,
            "policy_owner": self.policy_owner,
            "section_kind": self.section_kind,
            "original_text": self.original_text,
            "effective_text": self.effective_text,
            "is_amended": self.is_amended,
            "display_ref": self.display_ref,
            "amendment": self.amendment.to_dict() if self.amendment else None,
        }


def tokenize(text: str, keep_stopwords: bool = False) -> List[str]:
    """Normalize text for BM25 retrieval (numbers, hyphenations, synonyms)."""
    cleaned = text.lower()
    # Keep times like 17:00, percentages like 75%, decimals like 0.50
    cleaned = cleaned.replace("re-mark", "remark").replace("re-sit", "resit").replace("re-sat", "resat")
    cleaned = cleaned.replace("self-certify", "selfcertify").replace("short-loan", "shortloan")
    cleaned = cleaned.replace("special-consideration", "specialconsideration")
    cleaned = cleaned.replace("first-years", "firstyear").replace("first-year", "firstyear")
    cleaned = cleaned.replace("mature-entry", "matureentry")
    cleaned = cleaned.replace("non-refundable", "nonrefundable")
    raw_tokens = re.findall(r"\d+:\d+|\d+(?:\.\d+)?%?|[a-z]+", cleaned)
    out: List[str] = []
    for tok in raw_tokens:
        if tok in WORD_NUMBERS:
            tok = WORD_NUMBERS[tok]
        if tok in SYNONYM_MAP:
            tok = SYNONYM_MAP[tok]
        elif len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
            singular = tok[:-1]
            tok = SYNONYM_MAP.get(singular, singular)
        if not keep_stopwords and tok in STOPWORDS:
            continue
        out.append(tok)
    return out


class PolicyStore:
    """Loads Mopane University policies, applies Amendments Register, and indexes clauses."""

    AMENDMENT_RE = re.compile(
        r"\*\*(A\d+)\*\*\s*[—–-]\s*(.+?),\s*clause\s+(\d+\.\d+)\.\s*"
        r"With effect from\s+([^,]+),\s*the words\s*[“\"]([^”\"]+)[”\"]\s*"
        r"are replaced by\s*[“\"]([^”\"]+)[”\"]\.",
        re.IGNORECASE,
    )

    def __init__(self, policies_dir: Path | str):
        self.policies_dir = Path(policies_dir)
        self.amendments: Dict[str, Amendment] = {}        # amendment_id -> Amendment
        self.amendments_by_clause: Dict[str, Amendment] = {}  # clause_id -> Amendment
        self.clauses: Dict[str, Clause] = {}              # clause_id -> Clause
        self.policies_meta: List[Dict[str, object]] = []
        self._df: Counter = Counter()
        self._avg_dl: float = 1.0
        self._total_corpus_chars: int = 0
        self._load_all()
        self._build_index()

    def _load_all(self) -> None:
        if not self.policies_dir.exists():
            raise FileNotFoundError(f"Policies directory not found: {self.policies_dir}")

        # 1. Load Amendments Register first
        amendments_file = self.policies_dir / "99_amendments_register_2026.md"
        if amendments_file.exists():
            am_text = amendments_file.read_text(encoding="utf-8")
            self._total_corpus_chars += len(am_text)
            for match in self.AMENDMENT_RE.finditer(am_text):
                aid, pol_name, cid, eff_date, old_val, new_val = match.groups()
                am = Amendment(
                    amendment_id=aid.strip(),
                    policy_name=pol_name.strip(),
                    clause_id=cid.strip(),
                    effective_date=eff_date.strip(),
                    old_text=old_val.strip(),
                    new_text=new_val.strip(),
                    raw_text=match.group(0).strip(),
                )
                self.amendments[am.amendment_id] = am
                self.amendments_by_clause[am.clause_id] = am

        # 2. Load all 14 policy files
        for path in sorted(self.policies_dir.glob("[0-9][0-9]_*.md")):
            if path.name.startswith("99_"):
                continue
            text = path.read_text(encoding="utf-8")
            self._total_corpus_chars += len(text)
            self._parse_policy_file(path, text)

    def _parse_policy_file(self, path: Path, text: str) -> None:
        parts = path.stem.split("_")
        policy_num = int(parts[0])
        policy_code = parts[1] if len(parts) > 1 else f"P{policy_num}"

        title_match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else path.stem
        # Strip "Mopane University — " prefix for compact display
        short_title = re.sub(r"^Mopane University\s*[—–-]\s*", "", title).strip()

        owner_match = re.search(r"Policy owner:\s*([^·\n]+)", text)
        owner = owner_match.group(1).strip() if owner_match else "University"

        clause_ids_in_policy: List[str] = []

        # Parse numbered policy statements (**X.Y** ...)
        for m in re.finditer(r"^\*\*(\d+\.\d+)\*\*\s+(.+)$", text, re.MULTILINE):
            cid = m.group(1).strip()
            orig_body = m.group(2).strip()
            am = self.amendments_by_clause.get(cid)
            eff_body = orig_body
            if am is not None:
                if am.old_text not in orig_body:
                    raise ValueError(
                        f"Amendment {am.amendment_id} mismatch on clause {cid}: "
                        f"{am.old_text!r} not found in {orig_body!r}"
                    )
                eff_body = orig_body.replace(am.old_text, am.new_text, 1)

            self.clauses[cid] = Clause(
                clause_id=cid,
                policy_number=policy_num,
                policy_code=policy_code,
                policy_title=short_title,
                policy_owner=owner,
                section_kind="statement",
                original_text=orig_body,
                effective_text=eff_body,
                amendment=am,
            )
            clause_ids_in_policy.append(cid)

        # Parse named subsections (## X.1 Purpose, ## X.2 Scope, ## X.3 Definitions, ## X.12 Responsibilities, ## X.13 Review)
        sec_matches = list(re.finditer(r"^##\s+(\d+\.\d+)\s+(.+)$", text, re.MULTILINE))
        for idx, sm in enumerate(sec_matches):
            cid = sm.group(1).strip()
            heading = sm.group(2).strip()
            start = sm.end()
            # Ends at next ## heading or EOF
            next_h = re.search(r"^##\s+", text[start:], re.MULTILINE)
            end = start + next_h.start() if next_h else len(text)
            body = re.sub(r"\s+", " ", text[start:end].strip())
            if cid in self.clauses:
                continue
            kind = heading.lower().split()[0]
            self.clauses[cid] = Clause(
                clause_id=cid,
                policy_number=policy_num,
                policy_code=policy_code,
                policy_title=short_title,
                policy_owner=owner,
                section_kind=kind,
                original_text=body,
                effective_text=body,
                amendment=None,
            )
            clause_ids_in_policy.append(cid)

        self.policies_meta.append({
            "policy_number": policy_num,
            "policy_code": policy_code,
            "title": short_title,
            "owner": owner,
            "filename": path.name,
            "statement_count": sum(
                1 for cid in clause_ids_in_policy if self.clauses[cid].section_kind == "statement"
            ),
            "amended_clauses": [
                cid for cid in clause_ids_in_policy if self.clauses[cid].is_amended
            ],
        })

    def _build_index(self) -> None:
        total_len = 0
        for clause in self.clauses.values():
            # Index effective text + original text (so superseded claims still match the amended clause!)
            # Keep policy title separate so title words (like "Financial Aid") don't dilute IDF inside body text.
            combined = clause.effective_text
            if clause.is_amended:
                combined += f" {clause.original_text}"
            toks = tokenize(combined)
            clause.tokens = toks
            clause.token_counts = Counter(toks)
            total_len += len(toks)
            for tok in set(toks):
                self._df[tok] += 1
        self._avg_dl = total_len / max(len(self.clauses), 1)

    @property
    def full_corpus_estimated_tokens(self) -> int:
        return max(1, self._total_corpus_chars // 4)

    def get_clause(self, ref: str) -> Optional[Clause]:
        """Look up a clause by clause ID (e.g. '2.4') or amendment ID (e.g. 'A2')."""
        clean = ref.strip().upper()
        if clean in self.amendments:
            return self.clauses.get(self.amendments[clean].clause_id)
        return self.clauses.get(ref.strip())

    def search(
        self,
        query: str,
        top_k: int = 5,
        cited_refs: Optional[List[str]] = None,
        statements_only: bool = False,
    ) -> List[Tuple[Clause, float]]:
        """BM25 search across ALL 14 policies, boosting statements and force-including cited clauses."""
        q_tokens = tokenize(query)
        q_set = set(q_tokens)
        n_docs = len(self.clauses)
        k1 = 1.5
        b = 0.75

        scored: List[Tuple[Clause, float]] = []
        for clause in self.clauses.values():
            if statements_only and clause.section_kind != "statement":
                continue
            dl = max(len(clause.tokens), 1)
            score = 0.0
            overlap_body = 0
            body_toks = set(tokenize(clause.effective_text + " " + clause.original_text))
            for tok in q_set:
                tf = clause.token_counts.get(tok, 0)
                if tf == 0:
                    continue
                df = self._df.get(tok, 1)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                score += idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / self._avg_dl))
                if tok in body_toks:
                    overlap_body += 1

            # Mild preference for core numbered policy statements (X.4..X.11) over boilerplate Purpose/Scope/Definitions
            if clause.section_kind == "statement":
                score *= 1.35
                # Bonus for high body-token coverage
                if q_set:
                    score += 1.5 * (overlap_body / len(q_set))
            elif clause.section_kind in {"purpose", "scope", "review", "definitions"}:
                score *= 0.45

            scored.append((clause, score))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        results = scored[:top_k]

        # Force-include any explicitly cited clause so misattribution can ALWAYS be checked
        if cited_refs:
            present_ids = {c.clause_id for c, _ in results}
            for ref in cited_refs:
                c = self.get_clause(ref)
                if c and c.clause_id not in present_ids:
                    results.append((c, 0.0))
                    present_ids.add(c.clause_id)

        return results

    def summary(self) -> Dict[str, object]:
        statements = [c for c in self.clauses.values() if c.section_kind == "statement"]
        return {
            "policy_count": len(self.policies_meta),
            "statement_clause_count": len(statements),
            "total_section_count": len(self.clauses),
            "amendment_count": len(self.amendments),
            "full_corpus_estimated_tokens": self.full_corpus_estimated_tokens,
            "policies": self.policies_meta,
            "amendments": [
                self.amendments[aid].to_dict()
                for aid in sorted(self.amendments, key=lambda x: int(x[1:]))
            ],
        }
