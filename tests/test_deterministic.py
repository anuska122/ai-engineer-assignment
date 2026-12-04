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
def test_guard_allows_derived_and_flags_invented():
    ctx = "Premium 8,500 per month. Jhamsikhel surcharge NPR 500. Student 15% off Plus 5,200."
    assert unsupported_numbers("Premium at Jhamsikhel is NPR 9,000 a month.", ctx) == []
    assert unsupported_numbers("Plus with student discount is NPR 4,420.", ctx) == []
    assert unsupported_numbers("Premium is NPR 7,999.", ctx) == [7999.0]


# ---------------------------------------------------------------- retrieval floor per language mode
def test_retrieval_recall_floor():
    r = Retriever()
    by = {}
    for rec in RECS:
        if rec["kb_answerable"] is True and rec["kb_doc_ids"]:
            gold = {canonical_doc(d) for d in rec["kb_doc_ids"]}
            got = {c.doc for c, _ in r.search(rec["message"])}
            by.setdefault(rec["lang_mode"], []).append(len(gold & got) / len(gold))
    for mode, v in by.items():
        assert sum(v) / len(v) >= 0.9, mode
