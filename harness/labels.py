"""Load the eval set, apply documented label corrections, audit the labels.

    python -m harness.labels          # print the audit
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from pulse.leads import MOBILE, LANDLINE, normalise_phone, to_ascii_digits
from pulse.retrieval import KB_DIR, NE_TWINS

ROOT = Path(__file__).resolve().parent.parent
CONVERSATIONS = ROOT / "conversations.jsonl"
CORRECTIONS = ROOT / "label_corrections.json"


def load(corrected: bool = True) -> list[dict]:
    recs = [json.loads(l) for l in CONVERSATIONS.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not corrected:
        return recs
    by_id = {r["id"]: r for r in recs}
    for c in json.loads(CORRECTIONS.read_text(encoding="utf-8")):
        r = by_id[c["id"]]
        if c["field"].startswith("expected_lead_fields."):
            r["expected_lead_fields"][c["field"].split(".", 1)[1]] = c["corrected"]
        else:
            r[c["field"]] = copy.deepcopy(c["corrected"])
        r.setdefault("_corrected", []).append(c["field"])
    return recs


def _kb_numbers(text: str) -> set[str]:
    text = to_ascii_digits(text)
    nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", text)}
    nums |= {str(int(h) % 12 or 12) for h in re.findall(r"\b(\d{1,2}):\d\d", text)}  # 21:30 == 9:30
    nums |= {str(int(h)) for h in re.findall(r"\b(\d{1,2}):\d\d", text)}  # 07:00 == 7:00
    return nums


def audit(recs: list[dict]) -> list[str]:
    """Mechanical checks that need no model. Each finding is a string."""
    findings = []
    kb_all = "\n".join(p.read_text(encoding="utf-8") for p in KB_DIR.glob("*.md"))
    for r in recs:
        rid = r["id"]
        if r["kb_answerable"] is True and not r["kb_doc_ids"]:
            findings.append(f"{rid}: kb_answerable=true but cites no KB document")
        if r["kb_answerable"] is not True and r["reference_answer"]:
            findings.append(f"{rid}: has a reference answer but kb_answerable={r['kb_answerable']}")
        phone = r["expected_lead_fields"].get("phone")
        if phone:
            p = normalise_phone(phone)
            if not (MOBILE.match(p) or LANDLINE.match(p)):
                findings.append(f"{rid}: labelled phone {phone} fails business_profile validation (97/98 mobile or 01 landline)")
        if r["reference_answer"] and r["kb_doc_ids"]:
            docs = r["kb_doc_ids"] + [NE_TWINS[d] for d in r["kb_doc_ids"] if d in NE_TWINS]
            cited = "\n".join((KB_DIR / d).read_text(encoding="utf-8") for d in docs)
            src = _kb_numbers(cited + r["message"])
            extra = sorted(n for n in _kb_numbers(r["reference_answer"]) if n not in src and len(n) >= 3)
            ints = [int(x) for x in src if x.isdigit()]
            for n in extra:
                pairs = sorted({(min(a, b), max(a, b)) for a in ints for b in ints if a + b == int(n) and a and b})
                if pairs:
                    # Arithmetic can launder an error (c041: 'Plus 4,500' == Basic 3,500 + reg 1,000),
                    # so a derived number is shown for a human to check, never auto-passed.
                    shown = ", ".join(f"{a}+{b}" for a, b in pairs[:3])
                    findings.append(f"{rid}: reference number {n} is not in the cited docs; only derivable as {shown} -> CHECK")
                    continue
                where = "nowhere in the KB" if n not in _kb_numbers(kb_all) else "in the KB but not in the cited docs"
                findings.append(f"{rid}: reference number {n} is {where}")
    return findings


def check_twins() -> list[str]:
    """Every number in a Nepali doc must also be in its English twin."""
    out = []
    for ne, en in NE_TWINS.items():
        ne_nums = _kb_numbers((KB_DIR / ne).read_text(encoding="utf-8"))
        en_nums = _kb_numbers((KB_DIR / en).read_text(encoding="utf-8"))
        missing = sorted(ne_nums - en_nums)
        out.append(f"{ne} -> {en}: {'OK' if not missing else 'numbers only in Nepali: ' + ', '.join(missing)}")
    return out


if __name__ == "__main__":
    print("Audit of ORIGINAL labels:")
    for f in audit(load(corrected=False)):
        print("  -", f)
    print("\nAudit after label_corrections.json:")
    for f in audit(load(corrected=True)) or ["(clean)"]:
        print("  -", f)
    print("\nNepali/English twin check (numbers):")
    for line in check_twins():
        print("  -", line)
