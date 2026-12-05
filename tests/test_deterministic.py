"""Tests for every step that replaced a model call. Run: python -m pytest -q"""

import json
from pathlib import Path

import pytest

from pulse.engine import route, unsupported_numbers
from pulse.leads import extract_leads
from pulse.retrieval import Retriever, canonical_doc
from pulse.text import reply_language, reply_script_ok

ROOT = Path(__file__).resolve().parent.parent
RECS = [json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


# ---------------------------------------------------------------- leads on unseen inputs
@pytest.mark.parametrize("msg,field,want", [
    ("call me at 9841-234-567", "phone", "9841234567"),
    ("+977 980 555 1234 is my number", "phone", "9805551234"),
    ("मेरो फोन ९७४१२३४५६७", "phone", "9741234567"),
    ("number nau aath ek shunya ek do teen char panch chha", "phone", "9810123456"),
    ("my number 9841234567 cha", "phone", "9841234567"),            # trailing 'cha' is not a 6
    ("mero number 📞98📞41📞234📞567", "phone", "9841234567"),
    ("order id 9841234567 failed", "phone", None),                  # identifier, not a phone
    ("receipt no. 9812345678", "phone", None),
    ("my number is 1234567890", "phone", None),                     # fails 97/98
    ("WhatsApp us on 9801122334", "phone", None),                   # business's own number
    ("is the 6:30 class full", "phone", None),
    ("I'm Asha Tamang, looking for yoga", "name", "Asha Tamang"),
    ("I'm looking for yoga", "name", None),
    ("I am Interested in Plus", "name", None),
    ("mero naam Sita Rai ho", "name", "Sita Rai"),
    ("मेरो नाम हरि बहादुर हो", "name", "हरि बहादुर"),
    ("baluwatr ma spin cha?", "preferred_branch", "Baluwatar"),
    ("झम्सिखेलमा योग कति बजे?", "preferred_branch", "Jhamsikhel"),
    ("thamel or baluwatar, which is bigger?", "preferred_branch", None),  # two branches: no preference
])
def test_unseen_leads(msg, field, want):
    assert extract_leads(msg).as_dict()[field] == want


def test_echo_trap_bot_number_is_not_a_lead():
    hist = [{"role": "bot", "text": "Call 9812223344 for the corporate desk."}]
    assert extract_leads("ok I'll call 9812223344", hist).phone is None


# ---------------------------------------------------------------- language / script
@pytest.mark.parametrize("msg,lang", [
    ("Is there parking?", "en"),
    ("sauna thamel ma cha ki chhaina?", "ne_latin"),
    ("सौना कुन शाखामा छ?", "ne_deva"),
    ("Hello, म Plus plan बारे सोध्न चाहन्छु - monthly कति पर्छ?", "ne_deva"),
])
def test_reply_language(msg, lang):
    assert reply_language(msg) == lang


def test_script_check():
    assert reply_script_ok("सौना बालुवाटार र झम्सिखेलमा छ, Premium मा मात्र।", "devanagari")
    assert not reply_script_ok("Sauna is at Baluwatar.", "devanagari")
    assert reply_script_ok("Sauna Baluwatar ma chha.", "latin")


# ---------------------------------------------------------------- routing
def test_routing_matches_no_question_labels():
    for r in RECS:
        path = route(r["message"], extract_leads(r["message"], r["history"]))
        assert (path == "ack") == (r["kb_answerable"] is None), r["id"]


# ---------------------------------------------------------------- guard
def test_guard_allows_shown_arithmetic_and_flags_invented():
    ctx = ("Premium 8,500 per month. Jhamsikhel surcharge NPR 500. Student 15% off. Plus 5,200. "
           "Basic 3,500. Locker 800. Yoga 07:00 and 18:00.")
    # arithmetic is fine when the reply shows its operands
    assert unsupported_numbers("Premium is 8,500 plus the 500 surcharge, so NPR 9,000.", ctx) == []
    assert unsupported_numbers("Plus is 5,200; with the 15% student discount, 4,420.", ctx) == []
    # a bare derived number is not: 4,300 == 3,500 + 800 but is not Basic's price
    assert unsupported_numbers("Basic is NPR 4,300.", ctx) == [4300.0]
    assert unsupported_numbers("Premium is NPR 7,999.", ctx) == [7999.0]
    # clock times are checked as whole units, 12-hour equivalent allowed
    assert unsupported_numbers("Yoga is at 7:00 and 6:00 pm.", ctx) == []
    assert unsupported_numbers("Yoga is at 9:00.", ctx) == ["9:00"]


def test_echo_trap_with_trailing_digit_word():
    for bot in ("call Ram at 9841234567 (4 hours response)", "Thamel ko number 9841234567 cha"):
        hist = [{"role": "bot", "text": bot}]
        assert extract_leads("ok 9841234567 ma call garchu", hist).phone is None


# ---------------------------------------------------------------- retrieval floor per language mode
def test_retrieval_recall_floor():
    r = Retriever()
    by = {}
    for rec in RECS:
        if rec["kb_answerable"] is True and rec["kb_doc_ids"]:
            gold = {canonical_doc(d) for d in rec["kb_doc_ids"]}
            got = {d for d, _ in r.search_docs(rec["message"])}
            by.setdefault(rec["lang_mode"], []).append(len(gold & got) / len(gold))
    for mode, v in by.items():
        assert sum(v) / len(v) >= 0.9, mode


# ---------------------------------------------------------------- hybrid retrieval
def test_hybrid_catches_paraphrase_bm25_misses():
    pytest.importorskip("fastembed")
    q = "Can I hand my membership over to my brother?"   # no KB word for "transfer"
    hybrid = {d for d, _ in Retriever(dense=True).search_docs(q)}
    assert "18-membership-transfer.md" in hybrid
    assert len(hybrid) == 4                               # same context budget as BM25 alone


def test_bm25_only_path_is_unchanged(monkeypatch):
    # RETRIEVAL_DENSE=0 gives plain BM25, the fallback when fastembed is missing
    monkeypatch.setenv("RETRIEVAL_DENSE", "0")
    r = Retriever()
    assert r.dense is None and r.mode == "bm25"
    assert [d for d, _ in r.search_docs("सौना कुन शाखामा छ?")][0] == "19-amenities.md"


def test_falls_back_to_bm25_without_fastembed(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_fastembed(name, *a, **kw):
        if name.startswith("fastembed"):
            raise ImportError(name)
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", no_fastembed)
    r = Retriever(dense=True)
    assert r.dense is None and r.search_docs("Is there parking at Thamel?")


# ---------------------------------------------------------------- judge output schema
def test_judge_rejects_degenerate_verdicts():
    from harness.judge import well_formed
    ok = {"reply_type": "answer", "correctness": "partial",
          "claims": [{"claim": "Premium is NPR 8,500", "verdict": "supported"}]}
    assert well_formed(ok)
    assert not well_formed({**ok, "claims": [{" claim": "x", "verict": "supported"}]})   # misspelled keys
    assert not well_formed({**ok, "claims": ok["claims"] * 2})                          # repetition loop
    assert not well_formed({**ok, "reply_type": "maybe"})


# ---------------------------------------------------------------- harness robustness
def test_run_continues_past_a_failed_message(tmp_path, monkeypatch):
    from harness import run as R

    class Flaky:
        _calls = []

        def run(self, rec):
            if rec["id"] == "c002":
                raise RuntimeError("upstream 503")
            return {"reply": "ok", "status": "answered", "latency_s": 0.1, "provider_calls": 1, "calls": []}

    monkeypatch.setattr(R, "RESULTS", tmp_path)
    outs = R.run_system(Flaky(), RECS[:3], "t")
    assert [o["status"] for o in outs] == ["answered", "error", "answered"]
    assert outs[1]["latency_s"] is None


def test_numeric_grounding_joins_phone_numbers():
    from harness.metrics import _join_phones
    assert _join_phones("WhatsApp +977 980 112 2334") == "WhatsApp 9801122334"
    assert _join_phones("Basic 3,500 and 97.5% at 9:00") == "Basic 3,500 and 97.5% at 9:00"
