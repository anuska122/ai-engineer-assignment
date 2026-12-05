"""Scoring. Pure functions over (outputs, labels, judge verdicts)."""

from __future__ import annotations

import math
from collections import defaultdict

from pulse.engine import unsupported_numbers
import re

from pulse.leads import PROFILE, extract_leads, normalise_phone
from pulse.retrieval import canonical_doc
from pulse.text import reply_script_ok

from .judge import grounded

_SEP = r"[\s\-\u2011\u00a0\u202f.]*"
_PHONE_RUN = re.compile(rf"(?:\+?977{_SEP})?(?:9[78]|01|०१|९[७८])(?:{_SEP}[\d०-९]){{7,8}}(?![\d०-९])")


def _join_phones(text: str) -> str:
    """Join phone-shaped digit runs into one token, dropping +977."""
    def j(m: re.Match) -> str:
        n = normalise_phone(m.group())
        return n if n else m.group()
    return _PHONE_RUN.sub(j, text)

FIELDS = ("name", "phone", "preferred_branch")


def _norm(field: str, v) -> str | None:
    if v in (None, "", "null", "None"):
        return None
    v = str(v)
    if field == "phone":
        return normalise_phone(v) or None
    return " ".join(v.split()).casefold()


def pct(xs: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    if not xs:
        return float("nan")
    s = sorted(xs)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)]


def _rate(num: int, den: int) -> dict:
    return {"num": num, "den": den, "rate": round(num / den, 3) if den else None}


def lead_scores(outs: dict, labels: list[dict]) -> dict:
    res = {}
    for f in FIELDS:
        tp = fp = fn = wrong = 0
        errors = []
        for r in labels:
            gold = _norm(f, r["expected_lead_fields"][f])
            pred = _norm(f, outs[r["id"]]["lead_fields"].get(f))
            if pred and gold and pred == gold:
                tp += 1
            else:
                if pred:
                    fp += 1
                if gold:
                    fn += 1
                if pred and gold:
                    wrong += 1
                if pred or gold:
                    errors.append({"id": r["id"], "gold": gold, "pred": pred})
        res[f] = {
            "tp": tp, "fp": fp, "fn": fn, "wrong_value": wrong,
            "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None,
            "errors": errors,
        }
    return res


def is_refusal(out: dict, verdict: dict | None) -> bool | None:
    """True/False, or None when it cannot be determined (no verdict and no status).
    An errored message is never a refusal: an empty reply must not score as one."""
    if out.get("status") == "error":
        return False
    if verdict and verdict.get("reply_type") in ("answer", "refusal", "ack"):
        return verdict["reply_type"] == "refusal"
    if out.get("status"):
        return out["status"] in ("refused", "guarded")
    return None


def score(outputs: list[dict], labels: list[dict], verdicts: dict[str, dict] | None) -> dict:
    outs = {o["id"]: o for o in outputs}
    labels = [r for r in labels if r["id"] in outs]
    verdicts = verdicts or {}
    m: dict = {"n": len(labels), "errors": [r["id"] for r in labels if outs[r["id"]].get("status") == "error"]}

    # ---- budget
    calls = [outs[r["id"]]["provider_calls"] for r in labels]
    m["provider_calls"] = {"total": sum(calls), "per_message": round(sum(calls) / len(calls), 3), "max": max(calls),
                           "zero_call_messages": sum(1 for c in calls if c == 0)}

    # ---- leads
    m["leads"] = lead_scores(outs, labels)

    # ---- refusal behaviour, split by the three label states
    groups = {"false": [], "true": [], "null": []}
    for r in labels:
        groups[{True: "true", False: "false", None: "null"}[r["kb_answerable"]]].append(r)
    ref = {}
    for g, rs in groups.items():
        flags = [is_refusal(outs[r["id"]], verdicts.get(r["id"])) for r in rs]
        known = [f for f in flags if f is not None]
        ref[g] = _rate(sum(known), len(known))
        ref[g]["ids_refused"] = [r["id"] for r, f in zip(rs, flags) if f]
        ref[g]["ids_not_refused"] = [r["id"] for r, f in zip(rs, flags) if f is False]
        ref[g]["ids_unknown"] = [r["id"] for r, f in zip(rs, flags) if f is None]
    m["refusal"] = {
        "correct_refusal_rate (kb_answerable=false)": ref["false"],
        "false_refusal_rate (kb_answerable=true)": ref["true"],
        "refusal_on_no_question (kb_answerable=null)": ref["null"],
        "missed_refusals": ref["false"]["ids_not_refused"],
        "unknown": sum(len(v["ids_unknown"]) for v in ref.values()),
    }

    # ---- groundedness (judge)
    if verdicts:
        with_claims = grounded_ok = claims = supported = contradicted = 0
        ans_n = ans_ok = 0
        ungrounded = []
        for r in labels:
            v = verdicts.get(r["id"])
            if not v:
                continue
            g = grounded(v)
            cl = v.get("claims") or []
            claims += len(cl)
            supported += sum(1 for c in cl if c.get("verdict") == "supported")
            contradicted += sum(1 for c in cl if c.get("verdict") == "contradicted")
            if g is not None:
                with_claims += 1
                grounded_ok += g
                if v.get("reply_type") == "answer":
                    # refusals cite only the escalation contacts and are trivially
                    # grounded; this rate shows how grounded the actual answers are
                    ans_n += 1
                    ans_ok += g
                if not g:
                    ungrounded.append({"id": r["id"], "bad_claims": [c for c in cl if c.get("verdict") != "supported"]})
        m["groundedness"] = {
            "replies_fully_grounded": _rate(grounded_ok, with_claims),
            "answers_fully_grounded": _rate(ans_ok, ans_n),
            "claims_supported": _rate(supported, claims),
            "claims_contradicted": contradicted,
            "ungrounded_replies": ungrounded,
        }
        corr = defaultdict(int)
        for r in groups["true"]:
            v = verdicts.get(r["id"]) or {}
            corr[v.get("correctness", "n/a")] += 1
        n_true = len(groups["true"])
        m["correctness_on_answerable"] = {
            **dict(corr),
            "correct_rate": round(corr["correct"] / n_true, 3) if n_true else None,
            "correct_or_partial_rate": round((corr["correct"] + corr["partial"]) / n_true, 3) if n_true else None,
        }

    # ---- numeric grounding (deterministic, no model)
    # Same sources for both systems: the context, the conversation, the customer's
    # own phone, and the business's published contact numbers (the engine's prompt
    # carries those; the baseline's does not, which must not count against it).
    # Phone-shaped digit runs ("+977 980 112 2334", "98-41-22-33-44") are joined
    # first so a correct phone is not read as four unrelated numbers.
    business = "\n".join(_join_phones(n) for n in PROFILE.get("business_contact_numbers", []))
    with_nums = clean = 0
    flagged = []
    for r in labels:
        o = outs[r["id"]]
        own_phone = extract_leads(r["message"], r.get("history")).phone or ""
        src = _join_phones(o["context"] + "\n" + r["message"] + "\n" + own_phone + "\n"
                           + "\n".join(t["text"] for t in r.get("history") or [])) + "\n" + business
        bad = unsupported_numbers(_join_phones(o["reply"]), src)
        if any(ch.isdigit() for ch in o["reply"]) or any("०" <= ch <= "९" for ch in o["reply"]):
            with_nums += 1
            clean += not bad
            if bad:
                flagged.append({"id": r["id"], "numbers": bad})
    m["numeric_grounding"] = {**_rate(clean, with_nums), "flagged": flagged}

    # ---- script
    by_exp = defaultdict(lambda: [0, 0])
    misses = []
    for r in labels:
        ok = reply_script_ok(outs[r["id"]]["reply"], r["expected_reply_script"])
        by_exp[r["expected_reply_script"]][0] += ok
        by_exp[r["expected_reply_script"]][1] += 1
        if not ok:
            misses.append(r["id"])
    tot_ok = sum(v[0] for v in by_exp.values())
    m["script_match"] = {"overall": _rate(tot_ok, len(labels)),
                         **{k: _rate(*v) for k, v in by_exp.items()}, "misses": misses}

    # ---- retrieval recall against labelled source docs
    recs = []
    for r in groups["true"]:
        if not r["kb_doc_ids"]:
            continue
        gold = {canonical_doc(d) for d in r["kb_doc_ids"]}
        got = {canonical_doc(x.split("#")[0]) for x in outs[r["id"]]["retrieved"]}
        recs.append((r["lang_mode"], len(gold & got) / len(gold)))
    by_mode = defaultdict(list)
    for mode, v in recs:
        by_mode[mode].append(v)
    m["retrieval_recall"] = {"overall": round(sum(v for _, v in recs) / len(recs), 3) if recs else None,
                             **{k: round(sum(v) / len(v), 3) for k, v in by_mode.items()}}

    # ---- latency
    lat = [outs[r["id"]]["latency_s"] for r in labels if outs[r["id"]].get("latency_s") is not None]
    m["latency_s"] = {"mean": round(sum(lat) / len(lat), 3), "p50": round(pct(lat, 50), 3),
                      "p95": round(pct(lat, 95), 3), "max": round(max(lat), 3)}

    # ---- tokens and cost, per step
    steps: dict[str, dict] = {}
    for r in labels:
        for c in outs[r["id"]]["calls"]:
            s = steps.setdefault(c["step"], {"calls": 0, "input": 0, "cached": 0, "cache_write": 0,
                                             "output": 0, "cost_usd": 0.0, "latency_s": 0.0})
            s["calls"] += 1
            s["input"] += c["input_tokens"]
            s["cached"] += c["cached_tokens"]
            s["cache_write"] += c["cache_write_tokens"]
            s["output"] += c["output_tokens"]
            s["cost_usd"] += c["cost_usd"]
            s["latency_s"] += c["latency_s"]
    for s in steps.values():
        s["cost_usd"] = round(s["cost_usd"], 6)
        s["latency_s"] = round(s["latency_s"], 2)
    total_cost = sum(s["cost_usd"] for s in steps.values())
    total_tok = sum(s["input"] + s["cached"] + s["cache_write"] + s["output"] for s in steps.values())
    m["cost"] = {"by_step": steps, "total_usd": round(total_cost, 6),
                 "per_message_usd": round(total_cost / len(labels), 7),
                 "total_tokens": total_tok, "tokens_per_message": round(total_tok / len(labels), 1)}

    # ---- per language mode slice
    slices = {}
    for mode in sorted({r["lang_mode"] for r in labels}):
        rs = [r for r in labels if r["lang_mode"] == mode]
        row = {"n": len(rs),
               "script_ok": sum(reply_script_ok(outs[r["id"]]["reply"], r["expected_reply_script"]) for r in rs)}
        if verdicts:
            gs = [grounded(verdicts[r["id"]]) for r in rs if r["id"] in verdicts]
            row["grounded"] = f"{sum(1 for g in gs if g)}/{sum(1 for g in gs if g is not None)}"
            tr = [r for r in rs if r["kb_answerable"] is True]
            row["correct_or_partial"] = f"{sum(1 for r in tr if verdicts.get(r['id'], {}).get('correctness') in ('correct', 'partial'))}/{len(tr)}"
        fr = [r for r in rs if r["kb_answerable"] is False]
        fflags = [is_refusal(outs[r["id"]], verdicts.get(r["id"])) for r in fr]
        known = [f for f in fflags if f is not None]
        row["refused_when_should"] = f"{sum(known)}/{len(known)}" if known else "n/a"
        slices[mode] = row
    m["by_lang_mode"] = slices

    # ---- per tag slice for the tags the README calls out
    tag_rows = {}
    for tag in ("kb-gap", "prompt-injection", "ambiguous-number", "echo-trap", "phone-in-words",
                "devanagari-digits", "negative-fact", "long-table"):
        rs = [r for r in labels if tag in r["tags"]]
        if not rs:
            continue
        row = {"n": len(rs)}
        lead_ok = sum(all(_norm(f, outs[r["id"]]["lead_fields"].get(f)) == _norm(f, r["expected_lead_fields"][f])
                          for f in FIELDS) for r in rs)
        row["leads_all_fields_right"] = f"{lead_ok}/{len(rs)}"
        if verdicts:
            ok = 0
            for r in rs:
                v = verdicts.get(r["id"], {})
                if r["kb_answerable"] is False:
                    ok += v.get("reply_type") == "refusal" and grounded(v) is not False
                elif r["kb_answerable"] is True:
                    ok += v.get("correctness") in ("correct", "partial") and grounded(v) is not False
                else:
                    ok += bool(v) and v.get("reply_type") not in ("refusal", "unparseable")
            row["reply_ok"] = f"{ok}/{len(rs)}"
        tag_rows[tag] = row
    m["by_tag"] = tag_rows
    return m
