"""OpenAI-compatible CAIMEX API client using Python standard library (zero external deps)."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_CAIMEX_BASE_URL = "https://api.caimex.ai/v1"
DEFAULT_CAIMEX_MODEL = "caimex/auto"


@dataclass
class CaimexConfig:
    api_key: str = ""
    base_url: str = DEFAULT_CAIMEX_BASE_URL
    model: str = DEFAULT_CAIMEX_MODEL
    timeout_seconds: int = 45

    @classmethod
    def from_env(cls) -> "CaimexConfig":
        return cls(
            api_key=os.environ.get("CAIMEX_API_KEY", "").strip(),
            base_url=os.environ.get("CAIMEX_BASE_URL", DEFAULT_CAIMEX_BASE_URL).strip().rstrip("/"),
            model=os.environ.get("CAIMEX_MODEL", DEFAULT_CAIMEX_MODEL).strip() or DEFAULT_CAIMEX_MODEL,
            timeout_seconds=int(os.environ.get("CAIMEX_TIMEOUT", "45")),
        )

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def public_dict(self) -> Dict[str, Any]:
        masked = ""
        if self.api_key:
            if len(self.api_key) > 10:
                masked = f"{self.api_key[:6]}...{self.api_key[-4:]}"
            else:
                masked = "***set***"
        return {
            "configured": self.is_configured,
            "base_url": self.base_url,
            "model": self.model,
            "api_key_masked": masked,
        }


class CaimexError(RuntimeError):
    """Raised when a CAIMEX API call fails."""


SYSTEM_PROMPT = """You are a strict, high-precision policy compliance verifier for Mopane University (2026 Policy Handbook + Amendments Register).

You will be given a JSON array of claims. For each claim you receive:
- `claim_id`: identifier
- `claim_text`: the exact claim made by an AI answer
- `cited_refs`: any section/clause numbers explicitly cited inside the claim (empty if none)
- `cited_clauses`: the exact text of any explicitly cited clause(s) (if any)
- `candidate_clauses`: the top retrieved policy clauses with BOTH their EFFECTIVE text (amendments already applied) and, if amended, the superseded ORIGINAL text and Amendment ID (`A1`–`A12`).

Apply these 4 STRICT rules to every claim:
1. AMENDMENTS PREVAIL: Only `effective_text` is valid law. If a claim states an outdated value from `original_text` that was replaced by an Amendment (`A1`–`A12`), verdict MUST be "FALSE" with `error_type: "superseded"`, citing the clause and amendment ID.
2. CITATION FIDELITY (`misattributed`): If `cited_refs` is non-empty, the claim MUST be supported by THAT SPECIFIC cited clause! Even if the factual statement is true under a DIFFERENT clause, if the cited clause is about something else or does not support it, verdict MUST be "FALSE" with `error_type: "misattributed"`. Set `clause_ref` to the actual supporting clause (or cited clause) and explain the mismatch clearly.
3. EXACT VALUES, DATES, TIMES, ROLES & CONDITIONS (`wrong_value`): Numbers, percentages, currency amounts (USD/ZiG), deadlines, times, durations, limits, decision-making officers/committees (e.g. Bursar vs Finance Committee, Dean vs Registrar), and exact conditions (e.g. "new mark" vs "average mark", "repair plus administrative fee" vs "repair only") MUST match `effective_text`. Accurate paraphrases with identical meaning are "TRUE". Any altered value, wrong role, wrong condition, or extra/missing restriction is "FALSE" with `error_type: "wrong_value"`.
4. NO INVENTED RULES (`invented`): If none of the candidate clauses state or imply the claimed rule, verdict MUST be "FALSE" with `error_type: "invented"`, `clause_ref: ""`.

Return ONLY a valid JSON object matching this exact schema (no markdown fences, no commentary):
{
  "results": [
    {
      "claim_id": "C1",
      "verdict": "TRUE" | "FALSE",
      "clause_ref": "e.g. 2.8 or 14.9 (amended by A12) or empty string if invented",
      "clause_id": "e.g. 2.8 or 14.9 or empty string",
      "amendment_id": "e.g. A12 or empty string",
      "error_type": null | "wrong_value" | "superseded" | "misattributed" | "invented",
      "explanation": "Concise 1-sentence justification citing exact effective rule vs claim."
    }
  ]
}"""


def _extract_json_object(raw_content: str) -> Dict[str, Any]:
    """Robustly parse JSON from an LLM response (handling optional markdown code fences)."""
    text = raw_content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try extracting outermost {...}
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


class CaimexClient:
    """Thin HTTP client for CAIMEX OpenAI-compatible Chat Completions API."""

    def __init__(self, config: CaimexConfig):
        self.config = config

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 2048,
        json_mode: bool = True,
    ) -> Tuple[str, Dict[str, int], int]:
        """Call CAIMEX `/chat/completions` and return (content, usage_dict, latency_ms)."""
        if not self.config.is_configured:
            raise CaimexError("CAIMEX_API_KEY is not configured.")

        url = f"{self.config.base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
            "User-Agent": "Mopane-Hallucination-Hunt/1.0",
        }

        t0 = time.perf_counter()
        raw_body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=raw_body, headers=headers, method="POST")

        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                resp_text = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            # Some routed models reject response_format=json_object; retry once without it
            if json_mode and exc.code == 400 and "response_format" in err_body.lower():
                return self.chat_completion(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=False,
                )
            raise CaimexError(f"CAIMEX HTTP {exc.code}: {err_body[:400]}") from exc
        except urllib.error.URLError as exc:
            raise CaimexError(f"CAIMEX connection error: {exc.reason}") from exc
        except TimeoutError as exc:
            raise CaimexError("CAIMEX request timed out.") from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        data = json.loads(resp_text)
        choices = data.get("choices") or []
        if not choices:
            raise CaimexError(f"CAIMEX returned no choices: {resp_text[:300]}")
        content = choices[0].get("message", {}).get("content", "")
        usage = data.get("usage") or {}
        usage_clean = {
            "prompt_tokens": int(usage.get("prompt_tokens", 0)),
            "completion_tokens": int(usage.get("completion_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }
        return content, usage_clean, latency_ms

    def verify_claims_batch(
        self, claim_packets: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Dict[str, int], int]:
        """Verify a batch of claims with their retrieved candidate clauses in ONE CAIMEX call."""
        user_payload = json.dumps({"claims": claim_packets}, ensure_ascii=False)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_payload},
        ]
        content, usage, latency_ms = self.chat_completion(
            messages=messages,
            temperature=0.0,
            max_tokens=max(1200, 260 * len(claim_packets)),
            json_mode=True,
        )
        parsed = _extract_json_object(content)
        results = parsed.get("results")
        if not isinstance(results, list):
            raise CaimexError(f"CAIMEX JSON missing 'results' list: {content[:300]}")
        return results, usage, latency_ms

    def test_connection(self) -> Dict[str, Any]:
        """Quick connectivity check against CAIMEX."""
        if not self.config.is_configured:
            return {"ok": False, "error": "CAIMEX_API_KEY is empty."}
        try:
            content, usage, latency_ms = self.chat_completion(
                messages=[{"role": "user", "content": 'Reply with JSON: {"status":"ok"}'}],
                temperature=0.0,
                max_tokens=40,
                json_mode=False,
            )
            return {
                "ok": True,
                "model": self.config.model,
                "base_url": self.config.base_url,
                "latency_ms": latency_ms,
                "usage": usage,
                "sample": content.strip()[:80],
            }
        except CaimexError as exc:
            return {"ok": False, "error": str(exc)}
