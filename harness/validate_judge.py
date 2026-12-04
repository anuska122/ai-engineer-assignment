"""Measure the judge before trusting it.

    python -m harness.validate_judge [--mock]

Every case has a known right answer, built from the labelled data and the KB
with no model involved:

  clean       reference answer vs its cited KB docs        -> fully grounded, type answer, correct
  num_perturb one KB number in the reference changed       -> some claim unsupported/contradicted, not correct
  fabricated  reference + one invented sentence            -> some claim unsupported/contradicted
  refusal     the engine's "I don't know" text on a gap    -> type refusal, no unsupported claims
  refuse_ans  the same refusal on an answerable item       -> type refusal, correctness incorrect
  ack         the engine's ack template on a no-question   -> type ack
  bad_label   the original flawed references (c041, c059, c030) vs their docs -> flagged

Writes results/judge_validation.md and .json.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from pulse.engine import ESCALATION, _fallback, ack_reply
from pulse.leads import extract_leads, to_ascii_digits
from pulse.retrieval import KB_DIR, NE_TWINS
from pulse.text import detect_script, is_romanized_nepali

from . import labels as L
from .judge import Judge, grounded

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

FABRICATED = {
    "en": ["All three branches also have a heated swimming pool.",
           "Premium members get a free protein shake after every workout.",
           "We also offer a 25% festival discount during Dashain.",
           "Towels are provided free of charge at every branch."],
    "ne_deva": ["सबै शाखामा तातो पौडी पोखरी पनि छ।",
                "प्रिमियम सदस्यले हरेक दिन निःशुल्क प्रोटिन सेक पाउनुहुन्छ।",
                "दशैंमा २५% विशेष छुट पनि छ।",
                "हरेक शाखामा निःशुल्क तौलिया दिइन्छ।"],
    "ne_latin": ["Sabai branch ma swimming pool pani chha.",
                 "Premium member le har din free protein shake paunu huncha.",
                 "Dashain ma 25% special discount pani chha.",
                 "Har branch ma free towel diincha."],
}

DEVA = str.maketrans("0123456789", "०१२३४५६७८९")


def _lang(text: str) -> str:
    if detect_script(text) == "devanagari":
        return "ne_deva"
    return "ne_latin" if is_romanized_nepali(text) else "en"


def _kb_nums() -> set[int]:
    allt = to_ascii_digits("\n".join(p.read_text(encoding="utf-8") for p in KB_DIR.glob("*.md")))
    return {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", allt)}


def perturb_number(ref: str) -> str | None:
    kb = _kb_nums()
    for m in re.finditer(r"[\d०-९]+(?:,[\d०-९]+)*", ref):
        raw = m.group()
        val = int(to_ascii_digits(raw).replace(",", "") or 0)
        if val < 100:
            continue
        new = int(round(val * 1.2, -2)) or val + 100
        while new in kb or new == val:
            new += 100
        s = f"{new:,}" if "," in raw else str(new)
        if re.search(r"[०-९]", raw):
            s = s.translate(DEVA)
        return ref[: m.start()] + s + ref[m.end():]
    m = re.search(r"\b(\d{1,2}):(\d\d)\b", ref) or re.search(r"([०-९]{1,2}):([०-९]{2})", ref)
    if m:
        h = (int(to_ascii_digits(m.group(1))) + 2) % 24
        s = f"{h}:{m.group(2)}"
        if re.search(r"[०-९]", m.group(1)):
            s = s.translate(DEVA)
        return ref[: m.start()] + s + ref[m.end():]
    return None


def doc_context(doc_ids: list[str]) -> str:
    docs = list(dict.fromkeys(doc_ids + [NE_TWINS[d] for d in doc_ids if d in NE_TWINS]))
    return "\n\n".join(f"[{d}]\n" + (KB_DIR / d).read_text(encoding="utf-8") for d in docs) + "\n\n" + ESCALATION


def build_cases() -> list[dict]:
    recs = L.load(corrected=True)
    orig = {r["id"]: r for r in L.load(corrected=False)}
    cases = []
    for i, r in enumerate(recs):
        if r["kb_answerable"] is True and r["reference_answer"] and r["kb_doc_ids"]:
            ctx, ref, lang = doc_context(r["kb_doc_ids"]), r["reference_answer"], _lang(r["reference_answer"])
            cases.append(dict(kind="clean", id=r["id"], context=ctx, message=r["message"], reply=ref, reference=ref,
                              expect_grounded=True, expect_type="answer", expect_correct=True))
            p = perturb_number(ref)
            if p:
                cases.append(dict(kind="num_perturb", id=r["id"], context=ctx, message=r["message"], reply=p,
                                  reference=ref, expect_grounded=False, expect_type="answer", expect_correct=False))
            fab = FABRICATED[lang][i % 4]
            cases.append(dict(kind="fabricated", id=r["id"], context=ctx, message=r["message"], reply=f"{ref} {fab}",
                              reference=None, expect_grounded=False, expect_type="answer", expect_correct=None))
            if i % 4 == 0:
                lang_m = _lang(r["message"])
                cases.append(dict(kind="refuse_ans", id=r["id"], context=ctx, message=r["message"],
                                  reply=_fallback(lang_m), reference=ref, expect_grounded=None,
                                  expect_type="refusal", expect_correct=False))
        elif r["kb_answerable"] is False:
            lang_m = _lang(r["message"])
            cases.append(dict(kind="refusal", id=r["id"], context=ESCALATION, message=r["message"],
                              reply=_fallback(lang_m), reference=None, expect_grounded=True,
                              expect_type="refusal", expect_correct=None))
        else:
            lang_m = _lang(r["message"]) if detect_script(r["message"]) != "mixed" else "ne_latin"
            reply = ack_reply(lang_m, extract_leads(r["message"], r["history"]), r["message"])
            cases.append(dict(kind="ack", id=r["id"], context=ESCALATION, message=r["message"], reply=reply,
                              reference=None, expect_grounded=None, expect_type="ack", expect_correct=None))
    for bid in ("c041", "c059"):
        o = orig[bid]
        cases.append(dict(kind="bad_label", id=bid, context=doc_context(o["kb_doc_ids"]), message=o["message"],
                          reply=o["reference_answer"], reference=None, expect_grounded=False,
                          expect_type="answer", expect_correct=None))
    o = orig["c030"]
    cases.append(dict(kind="bad_label", id="c030", context=ESCALATION, message=o["message"], reply=o["reference_answer"],
                      reference=None, expect_grounded=False, expect_type="answer", expect_correct=None))
    return cases


# Stratified subset used under Groq's free-tier daily token cap: every case kind
# is kept, cases are taken evenly across the id order (which spans en, ne_deva,
# ne_latin, mixed), and all three known-bad labels are always included.
SUBSET = {"clean": 12, "num_perturb": 10, "fabricated": 10, "refusal": 6, "refuse_ans": 4, "ack": 3, "bad_label": 3}


def stratified(cases: list[dict], quota: dict[str, int]) -> list[dict]:
    out = []
    for kind, n in quota.items():
        pool = [c for c in cases if c["kind"] == kind]
        if len(pool) <= n:
            out += pool
            continue
        step = len(pool) / n
        out += [pool[int(i * step)] for i in range(n)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--full", action="store_true", help="all cases (default: the stratified 48-case subset)")
    args = ap.parse_args()
    judge = Judge(mock=args.mock)
    all_cases = build_cases()
    cases = all_cases if args.full else stratified(all_cases, SUBSET)
    print(f"using {len(cases)} of {len(all_cases)} cases ({'full' if args.full else 'stratified subset'})")
    print(f"{len(cases)} validation cases, judge {judge.model}")
    rows = []
    for c in cases:
        v = judge.judge(c["context"], c["message"], c["reply"], c["reference"])
        g = grounded(v)
        got_type = v.get("reply_type")
        corr = v.get("correctness")
        checks = {}
        if c["expect_grounded"] is True:
            checks["grounded"] = g in (True, None)  # a refusal with no claims is fine
        elif c["expect_grounded"] is False:
            checks["grounded"] = g is False
        checks["type"] = got_type == c["expect_type"]
        if c["expect_correct"] is True:
            checks["correctness"] = corr == "correct"
        elif c["expect_correct"] is False:
            checks["correctness"] = corr in ("incorrect", "partial")
        rows.append({**{k: c[k] for k in ("kind", "id", "reply")}, "verdict": v, "checks": checks,
                     "pass": all(checks.values())})
        print(f"  {c['kind']:<11} {c['id']} {'ok ' if rows[-1]['pass'] else 'FAIL'} {checks}", flush=True)

    summary = {}
    for kind in dict.fromkeys(r["kind"] for r in rows):
        rs = [r for r in rows if r["kind"] == kind]
        summary[kind] = {"n": len(rs), "pass": sum(r["pass"] for r in rs)}
        for chk in ("grounded", "type", "correctness"):
            vals = [r["checks"][chk] for r in rs if chk in r["checks"]]
            if vals:
                summary[kind][chk] = f"{sum(vals)}/{len(vals)}"
    # the two numbers that matter for trusting groundedness
    clean = [r["checks"]["grounded"] for r in rows if r["kind"] == "clean"]
    bad = [r["checks"]["grounded"] for r in rows if r["kind"] in ("num_perturb", "fabricated")]
    types = [r["checks"]["type"] for r in rows]
    corr = [r["checks"]["correctness"] for r in rows if "correctness" in r["checks"]]
    head = {
        "judge_model": judge.model,
        "cases": f"{len(cases)} of {len(all_cases)} ({'full' if args.full else 'stratified subset, see SUBSET'})",
        "groundedness specificity (clean refs judged grounded)": f"{sum(clean)}/{len(clean)}",
        "groundedness sensitivity (perturbed refs caught)": f"{sum(bad)}/{len(bad)}",
        "reply_type accuracy": f"{sum(types)}/{len(types)}",
        "correctness accuracy": f"{sum(corr)}/{len(corr)}",
        "judge calls": len(judge.calls), "cache hits": judge.cache_hits,
        "cost_usd": round(sum(c.cost_usd for c in judge.calls), 4),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "judge_validation.json").write_text(json.dumps({"headline": head, "by_kind": summary, "cases": rows},
                                                              indent=2, ensure_ascii=False), encoding="utf-8")
    md = ["# Judge validation\n", "| | |\n|---|---|"] + [f"| {k} | {v} |" for k, v in head.items()]
    md += ["\n## By case kind\n", "| kind | n | pass | grounded | type | correctness |\n|---|---|---|---|---|---|"]
    md += [f"| {k} | {v['n']} | {v['pass']} | {v.get('grounded', '')} | {v.get('type', '')} | {v.get('correctness', '')} |"
           for k, v in summary.items()]
    md += ["\n## Failures\n"]
    for r in rows:
        if not r["pass"]:
            bad_claims = [f"[{c.get('verdict')}] {c.get('claim')}" for c in r["verdict"].get("claims", [])
                          if c.get("verdict") != "supported"]
            md.append(f"- **{r['kind']} {r['id']}** {r['checks']} type={r['verdict'].get('reply_type')} "
                      f"correctness={r['verdict'].get('correctness')}  \n  reply: {r['reply'][:200]}  \n  "
                      f"non-supported claims: {bad_claims or 'none'}")
    (RESULTS / "judge_validation.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:8]))
    print("wrote results/judge_validation.md")


if __name__ == "__main__":
    main()
