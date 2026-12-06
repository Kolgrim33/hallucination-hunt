"""Unit and integration tests for Mopane University Hallucination Hunt."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import PolicyStore, VerificationEngine, extract_citations, split_claims
from engine.caimex_client import CaimexConfig, _extract_json_object
from scripts.benchmark import run_benchmark

POLICIES_DIR = ROOT / "data" / "Stage1-Tertiary-Hallucination-Hunt" / "policies_text"


class TestPolicyStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.store = PolicyStore(POLICIES_DIR)

    def test_loads_all_14_policies_and_12_amendments(self) -> None:
        self.assertEqual(len(self.store.policies_meta), 14)
        self.assertEqual(len(self.store.amendments), 12)
        statements = [c for c in self.store.clauses.values() if c.section_kind == "statement"]
        self.assertEqual(len(statements), 112)

    def test_amendments_override_base_clauses(self) -> None:
        c24 = self.store.get_clause("2.4")
        self.assertIsNotNone(c24)
        self.assertIn("60%", c24.effective_text)
        self.assertIn("50%", c24.original_text)
        self.assertEqual(c24.amendment.amendment_id, "A2")

        # Verify A11 (Health, Safety and Wellbeing Policy — contains a comma in policy title!)
        c135 = self.store.get_clause("13.5")
        self.assertIsNotNone(c135)
        self.assertTrue(c135.is_amended)
        self.assertEqual(c135.amendment.amendment_id, "A11")
        self.assertIn("eight", c135.effective_text)
        self.assertIn("six", c135.original_text)

        # Lookup by amendment ID directly
        self.assertEqual(self.store.get_clause("A12").clause_id, "14.9")


class TestClaimSplitter(unittest.TestCase):
    def test_strips_intros_and_extracts_citations(self) -> None:
        text = (
            "Here are the key points of the Tuition Fees and Payments Policy. "
            "Remaining tuition must be settled by the end of week eight of the semester (Section 2.11). "
            "Students who owe over USD 100 when exams begin are barred from sitting them."
        )
        claims = split_claims(text)
        self.assertEqual(len(claims), 2)
        self.assertEqual(claims[0].cited_refs, ["2.11"])
        self.assertEqual(claims[1].cited_refs, [])

    def test_bullets_and_amendment_citations(self) -> None:
        text = "- CCTV footage is kept for 14 days (Amendment A8).\n- Passwords need 14 chars (Clause 9.4)."
        claims = split_claims(text)
        self.assertEqual(len(claims), 2)
        self.assertEqual(extract_citations(claims[0].text), ["A8"])
        self.assertEqual(extract_citations(claims[1].text), ["9.4"])


class TestVerificationEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = VerificationEngine(POLICIES_DIR, caimex_config=CaimexConfig(api_key=""))

    def test_catches_all_four_hallucination_types(self) -> None:
        text = (
            "Registration is only confirmed once 50% of the semester's tuition has been paid. "
            "Remaining tuition must be settled by the end of week eight of the semester (Section 2.11). "
            "The campus clinic closes at 18:00 on weekdays. "
            "Students may be represented by a lawyer at an appeal hearing. "
            "To qualify for a bursary, monthly household income must be under USD 800."
        )
        res = self.engine.verify_text(text, mode="local")
        claims = res["claims"]
        self.assertEqual(len(claims), 5)

        self.assertEqual(claims[0]["verdict"], "FALSE")
        self.assertEqual(claims[0]["error_type"], "superseded")
        self.assertEqual(claims[0]["amendment_id"], "A2")

        self.assertEqual(claims[1]["verdict"], "FALSE")
        self.assertEqual(claims[1]["error_type"], "misattributed")

        self.assertEqual(claims[2]["verdict"], "FALSE")
        self.assertEqual(claims[2]["error_type"], "wrong_value")

        self.assertEqual(claims[3]["verdict"], "FALSE")
        self.assertEqual(claims[3]["error_type"], "invented")

        self.assertEqual(claims[4]["verdict"], "TRUE")
        self.assertEqual(claims[4]["clause_id"], "12.5")
        self.assertEqual(claims[4]["amendment_id"], "A10")

    def test_caimex_guardrail_enforces_misattribution(self) -> None:
        # Even if an LLM erroneously returns TRUE with clause 2.5 when claim cited Section 2.11,
        # the deterministic guardrail must override to FALSE (misattributed).
        claim = split_claims(
            "Remaining tuition must be settled by the end of week eight of the semester (Section 2.11)."
        )[0]
        raw_llm = {
            "claim_id": "C1",
            "verdict": "TRUE",
            "clause_id": "2.5",
            "amendment_id": "",
            "error_type": None,
            "explanation": "Matches 2.5.",
        }
        guarded = self.engine._post_validate_caimex_result(claim, raw_llm)
        self.assertEqual(guarded.verdict, "FALSE")
        self.assertEqual(guarded.error_type, "misattributed")

    def test_json_extractor_handles_markdown_fences(self) -> None:
        fenced = '```json\n{"results": [{"claim_id": "C1", "verdict": "TRUE"}]}\n```'
        parsed = _extract_json_object(fenced)
        self.assertEqual(parsed["results"][0]["verdict"], "TRUE")

    def test_practice_benchmark_100_percent(self) -> None:
        summary = run_benchmark(mode="local", verbose=False)
        self.assertEqual(summary["splitter_exact_items"], "20/20")
        self.assertEqual(summary["mistake_count"], 0)
        self.assertTrue(summary["verdict_accuracy"].startswith("84/84"))
        self.assertTrue(summary["supported_with_valid_ref"].startswith("49/49"))


if __name__ == "__main__":
    unittest.main()
