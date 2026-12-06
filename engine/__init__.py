"""Mopane University Hallucination Hunt verification engine."""

from .policy_store import Amendment, Clause, PolicyStore
from .claim_splitter import ExtractedClaim, extract_citations, split_claims
from .verifier import VerificationEngine

__all__ = [
    "Amendment",
    "Clause",
    "PolicyStore",
    "ExtractedClaim",
    "extract_citations",
    "split_claims",
    "VerificationEngine",
]
