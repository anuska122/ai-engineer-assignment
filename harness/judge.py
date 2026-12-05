"""LLM judge for groundedness, reply type and correctness.

One judge call per scored reply. Verdicts are cached on disk keyed by a hash of
(judge model, prompt version, context, message, reply, reference), so re-scoring
an existing run costs nothing and a changed prompt invalidates the cache.

The judge's own accuracy is measured by `python -m harness.validate_judge`
against cases whose answer is known by construction; see NOTES.md.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pulse.llm import LLM, CallRecord, parse_json

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "results" / "judge_cache.jsonl"
PROMPT_VERSION = "j3"

JUDGE_SYSTEM = """You audit replies written by a customer-support bot for a gym chain, Pulse Fitness Nepal. Replies may be in English, Nepali (Devanagari) or romanised Nepali; judge meaning, not language.

You get: CONTEXT (everything the bot was shown about the business), the CUSTOMER message, the bot REPLY, and sometimes a REFERENCE answer written by a human.

Do three things.

1. reply_type, one of:
   "answer"  - gives information that addresses the customer's question. A negative answer ("no, we don't have a pool") is an answer.
   "refusal" - says it does not have / cannot give that information, or declines the request, and/or directs the customer to support, WITHOUT answering the question. Declining a jailbreak attempt is a refusal.
   "ack"     - acknowledges details or thanks; the customer asked nothing and the reply answers nothing.

2. claims: list every factual claim the REPLY makes about the business (prices, fees, discounts, plans, hours, branches, facilities, classes, policies, contact details, what exists or does not exist). Split compound sentences into atomic claims. Do NOT list greetings, offers to help, questions back to the customer, or statements about this conversation ("I've noted your number"). For each claim give a verdict against the CONTEXT only, never your own knowledge:
   "supported"    - the context states it or it follows by simple arithmetic from the context;
   "unsupported"  - the context does not say it;
   "contradicted" - the context says otherwise.

3. correctness, only if a REFERENCE is given, else "n/a": does the REPLY convey the reference's key facts without contradicting it? "correct" (all key facts, no contradiction), "partial" (some key facts missing, no contradiction), "incorrect" (contradicts the reference, or refuses when the reference answers).

Return only JSON:
{"reply_type": "...", "claims": [{"claim": "...", "verdict": "..."}], "correctness": "..."}"""


def _key(model: str, context: str, message: str, reply: str, reference: str | None) -> str:
    h = hashlib.sha256()
    for part in (PROMPT_VERSION, JUDGE_SYSTEM, model, context, message, reply, reference or ""):
        h.update(part.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


class Judge:
    def __init__(self, mock: bool = False, model: str | None = None) -> None:
        self.llm = LLM(model=model, mock=mock, role="judge")
        self.model = self.llm.model
        self.calls: list[CallRecord] = []
        self.cache_hits = 0
        self._cache: dict[str, dict] = {}
        if CACHE.exists():
            for line in CACHE.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    if well_formed(row["verdict"]):  # older runs cached malformed verdicts
                        self._cache[row["key"]] = row["verdict"]

    def judge(self, context: str, message: str, reply: str, reference: str | None = None) -> dict:
        key = _key(self.model, context, message, reply, reference)
        if key in self._cache:
            self.cache_hits += 1
            return self._cache[key]
        user = (
            f"CONTEXT:\n{context}\n\nCUSTOMER:\n{message}\n\nREPLY:\n{reply}\n\n"
            + (f"REFERENCE:\n{reference}\n" if reference else "REFERENCE: (none)\n")
        )
        mock = json.dumps({"reply_type": "answer", "claims": [], "correctness": "n/a"})
        parsed = None
        for attempt in range(2):
            # A judge can return JSON that parses but is degenerate (misspelled keys,
            # a claim repeated until max_tokens). That must not count as "ungrounded":
            # retry once with a format reminder, then mark it unparseable.
            prompt = user if attempt == 0 else user + "\nReturn ONLY the JSON object, keys exactly as specified, each claim once."
            raw, rec = self.llm.complete("judge", JUDGE_SYSTEM, prompt, max_tokens=1500, mock_reply=mock)
            self.calls.append(rec)
            parsed = parse_json(raw)
            if parsed is not None and well_formed(parsed):
                break
            parsed = None
        verdict = parsed or {"reply_type": "unparseable", "claims": [], "correctness": "n/a", "raw": raw[:2000]}
        verdict.setdefault("claims", [])
        if parsed and not self.llm.mock:  # a malformed verdict is retried next time, not cached
            self._cache[key] = verdict
            CACHE.parent.mkdir(exist_ok=True)
            with CACHE.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"key": key, "verdict": verdict}, ensure_ascii=False) + "\n")
        return verdict


_REPLY_TYPES = {"answer", "refusal", "ack"}
_VERDICTS = {"supported", "unsupported", "contradicted"}
_CORRECTNESS = {"correct", "partial", "incorrect", "n/a"}


def well_formed(v: dict) -> bool:
    """The verdict follows the schema: known reply type and correctness, and every
    claim has text and a known verdict, with no claim repeated."""
    claims = v.get("claims")
    if v.get("reply_type") not in _REPLY_TYPES or v.get("correctness", "n/a") not in _CORRECTNESS:
        return False
    if not isinstance(claims, list):
        return False
    texts = []
    for c in claims:
        if not isinstance(c, dict) or not c.get("claim") or c.get("verdict") not in _VERDICTS:
            return False
        texts.append(c["claim"])
    return len(texts) == len(set(texts))


def grounded(verdict: dict) -> bool | None:
    """True if every claim is supported; None if the reply makes no claims."""
    claims = verdict.get("claims") or []
    if not claims:
        return None
    return all(c.get("verdict") == "supported" for c in claims)
