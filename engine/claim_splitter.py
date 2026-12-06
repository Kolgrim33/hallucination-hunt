"""Claim splitter and inline citation extractor."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

# Matches citations such as: (Section 2.11), Clause 4.4, §10.8, Amendment A2, (A12), Section 14.9
CITATION_RE = re.compile(
    r"(?:\b(?:Section|Sec\.?|Clause|Para\.?|Paragraph|Rule)\s*(\d+\.\d+)"
    r"|§\s*(\d+\.\d+)"
    r"|\bAmendment\s*(A\d+)\b"
    r"|\(\s*(A\d+)\s*\))",
    re.IGNORECASE,
)

# Standalone boilerplate lead-in sentences to skip (not factual claims)
INTRO_SENTENCE_RE = re.compile(
    r"^(?:"
    r"here\s+(?:are|is)\s+(?:the\s+)?(?:key\s+points?|main\s+rules?|summary|overview|details?)\b[^.!?]*[.!?:]?$"
    r"|(?:the\s+)?[A-Z][A-Za-z,&\s-]+\s+Policy\s+(?:says|states|sets\s+out|covers|includes)\s+the\s+following[.!?:]?$"
    r"|(?:below\s+are|the\s+following\s+(?:are|summarises?))\b[^.!?]*[.!?:]?$"
    r"|(?:in\s+summary|to\s+summarise|to\s+summarize)[,:]?$"
    r")",
    re.IGNORECASE,
)

# Inline lead-in prefixes before the first actual claim
INLINE_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:Under|According\s+to|Per|In)\s+(?:the|Mopane\s+University['’]s)\s+[A-Za-z,&\s-]+?\s+Policy,\s+"
    r")",
    re.IGNORECASE,
)

# Bullet / numbered list markers at start of a line
BULLET_RE = re.compile(r"^\s*(?:[-*•–—]|\d+[.)]|[a-zA-Z][.)])\s+")


@dataclass
class ExtractedClaim:
    claim_id: str
    text: str
    clean_text: str  # Text with parenthetical citations stripped for cleaner semantic matching
    cited_refs: List[str] = field(default_factory=list)


def extract_citations(text: str) -> List[str]:
    """Return all explicitly cited clause or amendment IDs in order of appearance."""
    refs: List[str] = []
    seen = set()
    for match in CITATION_RE.finditer(text):
        for group in match.groups():
            if group:
                val = group.upper() if group.lower().startswith("a") else group
                if val not in seen:
                    seen.add(val)
                    refs.append(val)
    return refs


def strip_citations(text: str) -> str:
    """Remove parenthetical citations like '(Section 2.11)' for cleaner semantic comparison."""
    cleaned = re.sub(
        r"\s*\(\s*(?:(?:Section|Sec\.?|Clause|Amendment)\s*)?(?:\d+\.\d+|A\d+)(?:\s*[,;/]\s*(?:(?:Section|Sec\.?|Clause|Amendment)\s*)?(?:\d+\.\d+|A\d+))*\s*\)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _protect_abbreviations(text: str) -> str:
    """Protect dots inside decimals, clause numbers (2.11), and common abbreviations."""
    protected = text
    # Protect decimal / clause numbers like 2.11, 0.50, USD 0.20
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", protected)
    # Protect common abbreviations
    for abbr in ("Dr", "Mr", "Mrs", "Ms", "Prof", "St", "Sec", "No", "e.g", "i.e", "etc", "vs"):
        protected = re.sub(rf"\b({re.escape(abbr)})\.", r"\1<DOT>", protected, flags=re.IGNORECASE)
    return protected


def _restore_abbreviations(text: str) -> str:
    return text.replace("<DOT>", ".")


def split_claims(raw_text: str) -> List[ExtractedClaim]:
    """Split an AI-generated answer or judge prompt into atomic claims."""
    if not raw_text or not raw_text.strip():
        return []

    # Normalize newlines and whitespace
    lines = [line.strip() for line in raw_text.replace("\r\n", "\n").split("\n") if line.strip()]
    raw_sentences: List[str] = []

    for line in lines:
        line = BULLET_RE.sub("", line).strip()
        if not line:
            continue
        protected = _protect_abbreviations(line)
        # Split on sentence-ending punctuation followed by whitespace and uppercase/digit/quote
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])", protected)
        for part in parts:
            restored = _restore_abbreviations(part).strip()
            if restored:
                raw_sentences.append(restored)

    claims: List[ExtractedClaim] = []
    idx = 1
    for sent in raw_sentences:
        # Skip pure intro fluff sentences
        if INTRO_SENTENCE_RE.match(sent):
            continue
        # Strip inline lead-in like "Under the Tuition Fees and Payments Policy, "
        stripped = INLINE_PREFIX_RE.sub("", sent).strip()
        if not stripped or len(stripped) < 4:
            continue
        # Ensure first letter is capitalized if inline prefix was removed
        if stripped != sent and stripped[0].islower():
            stripped = stripped[0].upper() + stripped[1:]

        cited = extract_citations(stripped)
        clean = strip_citations(stripped)
        claims.append(
            ExtractedClaim(
                claim_id=f"C{idx}",
                text=stripped,
                clean_text=clean,
                cited_refs=cited,
            )
        )
        idx += 1

    return claims
