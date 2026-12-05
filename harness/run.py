"""One command to run a system over the eval set, judge it, and score it.

    python -m harness.run --all                       # baseline + engine + comparison
    python -m harness.run --system engine             # just the engine
    python -m harness.run --system baseline
    python -m harness.run --system engine --context full --tag engine-full
    python -m harness.run --system engine --mock --no-judge   # offline smoke test
    python -m harness.run --rescore engine            # re-score saved outputs (judge cache makes it free)
    python -m harness.run --compare baseline engine

Writes results/<tag>_outputs.jsonl, <tag>_judge.jsonl, <tag>_report.json, <tag>_report.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import labels as L
from .judge import Judge
from .metrics import score

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def run_system(system, recs: list[dict], tag: str, resume: bool = False) -> list[dict]:
    path = RESULTS / f"{tag}_outputs.jsonl"
    done: dict[str, dict] = {}
    if resume and path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                o = json.loads(line)
                if o.get("status") != "error":
                    done[o["id"]] = o
        print(f"  resuming: {len(done)} messages already done", flush=True)
    outs = []
    with path.open("w", encoding="utf-8") as fh:
        for i, r in enumerate(recs, 1):
            if r["id"] in done:
                outs.append(done[r["id"]])
                fh.write(json.dumps(done[r["id"]], ensure_ascii=False) + "\n")
                continue
            try:
                o = system.run(r)
            except Exception as e:  # one bad call must not throw away a paid run
                print(f"  !! {r['id']} failed: {type(e).__name__}: {e}", flush=True)
                if "per day" in str(e):
                    print("  daily token quota reached: stopping. Re-run later with --resume.", flush=True)
                    fh.flush()
                    raise SystemExit(2)
                o = {"reply": "", "status": "error", "path": "error", "error": f"{type(e).__name__}: {e}",
                     "lead_fields": {}, "reply_language": None, "retrieved": [], "context": "",
                     "guard_flags": [], "calls": [], "provider_calls": 0, "timings_s": {}, "latency_s": None}
                paid = [c.to_dict() for c in getattr(system, "_calls", [])]  # calls billed before the crash
                o["calls"], o["provider_calls"] = paid, len(paid)
            o["id"] = r["id"]
            outs.append(o)
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
            print(f"  [{i:>2}/{len(recs)}] {r['id']} calls={o['provider_calls']} {o['latency_s'] or 0:.2f}s  {(o['reply'] or '')[:70]!r}",
                  flush=True)
    return outs


def judge_outputs(outs: list[dict], recs: list[dict], tag: str, mock: bool) -> tuple[dict, dict]:
    judge = Judge(mock=mock)
    by_id = {r["id"]: r for r in recs}
    verdicts = {}
    for o in outs:
        r = by_id[o["id"]]
        if o.get("status") == "error":
            continue  # scored as a failure in metrics, never judged
        try:
            verdicts[o["id"]] = judge.judge(o["context"], r["message"], o["reply"], r.get("reference_answer"))
        except Exception as e:
            print(f"  !! judge failed on {o['id']}: {type(e).__name__}: {e}", flush=True)
    with (RESULTS / f"{tag}_judge.jsonl").open("w", encoding="utf-8") as fh:
        for k, v in verdicts.items():
            fh.write(json.dumps({"id": k, **v}, ensure_ascii=False) + "\n")
    cost = sum(c.cost_usd for c in judge.calls)
    meta = {"judge_model": judge.model, "judge_calls": len(judge.calls), "judge_cache_hits": judge.cache_hits,
            "judge_cost_usd": round(cost, 4)}
    return verdicts, meta


def fmt_rate(d: dict | None) -> str:
    if not d or d.get("den") in (None, 0):
        return "n/a"
    return f"{d['rate']:.1%} ({d['num']}/{d['den']})"


def render(tag: str, meta: dict, m: dict, m_orig: dict | None) -> str:
    L_ = []
    a = L_.append
    a(f"# Eval report: {tag}\n")
    a(f"- system: `{meta['system']}`, model `{meta['model']}`, run {meta['started']}, {m['n']} messages")
    if meta.get("retrieval"):
        a(f"- retrieval: {meta['retrieval']}" + (f", top {meta.get('k')} docs" if meta['system'].startswith('engine') else ""))
    errs = m.get("errors") or []
    if errs:
        a(f"- **{len(errs)} messages errored and are scored as failures: {errs}**")
    a(f"- labels: corrected (label_corrections.json); judge: `{meta.get('judge_model', 'none')}`")
    for n in meta.get("notes", []):
        a(f"- note: {n}")
    a("\n## Headline\n")
    a("| metric | value |\n|---|---|")
    a(f"| provider calls / message | {m['provider_calls']['per_message']} (total {m['provider_calls']['total']}, max {m['provider_calls']['max']}, zero-call msgs {m['provider_calls']['zero_call_messages']}) |")
    for f, v in m["leads"].items():
        p = "n/a" if v["precision"] is None else f"{v['precision']:.2f}"
        rc = "n/a" if v["recall"] is None else f"{v['recall']:.2f}"
        a(f"| lead `{f}` precision / recall | {p} / {rc} (tp {v['tp']}, fp {v['fp']}, fn {v['fn']}, wrong value {v['wrong_value']}) |")
    if "groundedness" in m:
        a(f"| replies fully grounded (judge) | {fmt_rate(m['groundedness']['replies_fully_grounded'])} |")
        a(f"| claims supported (judge) | {fmt_rate(m['groundedness']['claims_supported'])}, contradicted {m['groundedness']['claims_contradicted']} |")
        c = m["correctness_on_answerable"]
        if c.get("correct_rate") is not None:
            a(f"| answerable items correct / correct-or-partial (judge vs reference) | {c['correct_rate']:.1%} / {c['correct_or_partial_rate']:.1%} |")
        a(f"| answers fully grounded (reply_type=answer only) | {fmt_rate(m['groundedness']['answers_fully_grounded'])} |")
    a(f"| numeric grounding (deterministic) | {fmt_rate(m['numeric_grounding'])} |")
    r = m["refusal"]
    a(f"| correct-refusal rate (kb_answerable=false) | {fmt_rate(r['correct_refusal_rate (kb_answerable=false)'])} |")
    if r.get("unknown"):
        a(f"| refusal could not be determined (no judge verdict / no status) | {r['unknown']} items, excluded from the rates above |")
    a(f"| false-refusal rate (kb_answerable=true) | {fmt_rate(r['false_refusal_rate (kb_answerable=true)'])} |")
    a(f"| refused when no question asked (null) | {fmt_rate(r['refusal_on_no_question (kb_answerable=null)'])} |")
    a(f"| script match | {fmt_rate(m['script_match']['overall'])} |")
    a(f"| retrieval recall vs labelled docs | {m['retrieval_recall']['overall']} |")
    lat = m["latency_s"]
    a(f"| latency mean / p50 / p95 / max (s) | {lat['mean']} / {lat['p50']} / {lat['p95']} / {lat['max']} |")
    a(f"| cost total / per message (USD) | ${m['cost']['total_usd']:.4f} / ${m['cost']['per_message_usd']:.6f} |")
    a(f"| tokens total / per message | {m['cost']['total_tokens']} / {m['cost']['tokens_per_message']} |")

    a("\n## Cost by step\n")
    a("| step | calls | input | cached | cache write | output | cost USD | share | model time s |\n|---|---|---|---|---|---|---|---|---|")
    tot = m["cost"]["total_usd"] or 1
    for s, v in m["cost"]["by_step"].items():
        a(f"| {s} | {v['calls']} | {v['input']} | {v['cached']} | {v['cache_write']} | {v['output']} | {v['cost_usd']:.5f} | {v['cost_usd'] / tot:.0%} | {v['latency_s']} |")
    if meta.get("judge_model"):
        a(f"\nEval overhead (not part of the per-message budget): judge `{meta.get('judge_model')}` "
          f"{meta.get('judge_calls', 0)} calls, {meta.get('judge_cache_hits', 0)} cache hits, ${meta.get('judge_cost_usd', 0)}.")
    else:
        a("\nNot judged in this run: groundedness, correctness and refusal metrics need "
          f"`python -m harness.run --rescore {tag}`.")
    a(f"One-off indexing: {meta['index_build_s'] * 1000:.1f} ms, 0 provider calls (rebuilt on every KB upload).")

    a("\n## By language mode\n")
    keys = list(next(iter(m["by_lang_mode"].values())).keys())
    a("| mode | " + " | ".join(keys) + " |\n|" + "---|" * (len(keys) + 1))
    for mode, row in m["by_lang_mode"].items():
        a(f"| {mode} | " + " | ".join(str(row[k]) for k in keys) + " |")
    a(f"\nRetrieval recall by mode: " + ", ".join(f"{k} {v}" for k, v in m["retrieval_recall"].items() if k != "overall"))

    a("\n## By tag\n")
    keys = sorted({k for row in m["by_tag"].values() for k in row})
    a("| tag | " + " | ".join(keys) + " |\n|" + "---|" * (len(keys) + 1))
    for tag, row in m["by_tag"].items():
        a(f"| {tag} | " + " | ".join(str(row.get(k, '')) for k in keys) + " |")

    a("\n## Failures to read\n")
    for f, v in m["leads"].items():
        if v["errors"]:
            a(f"- lead `{f}`: " + "; ".join(f"{e['id']} gold={e['gold']} pred={e['pred']}" for e in v["errors"]))
    a(f"- missed refusals: {r['missed_refusals'] or 'none'}")
    a(f"- refused answerable items: {r['false_refusal_rate (kb_answerable=true)'].get('ids_refused') or 'none'}")
    a(f"- refused no-question items: {r['refusal_on_no_question (kb_answerable=null)'].get('ids_refused') or 'none'}")
    a(f"- script misses: {m['script_match']['misses'] or 'none'}")
    a(f"- numeric guard flags: {m['numeric_grounding']['flagged'] or 'none'}")
    if "groundedness" in m:
        for u in m["groundedness"]["ungrounded_replies"]:
            a(f"- ungrounded {u['id']}: " + " | ".join(f"[{c.get('verdict')}] {c.get('claim')}" for c in u["bad_claims"]))

    if m_orig:
        a("\n## Same run scored against the ORIGINAL labels\n")
        a("| metric | corrected labels | original labels |\n|---|---|---|")
        a(f"| phone precision | {m['leads']['phone']['precision']} | {m_orig['leads']['phone']['precision']} |")
        a(f"| phone recall | {m['leads']['phone']['recall']} | {m_orig['leads']['phone']['recall']} |")
        a(f"| correct-refusal rate | {fmt_rate(m['refusal']['correct_refusal_rate (kb_answerable=false)'])} | {fmt_rate(m_orig['refusal']['correct_refusal_rate (kb_answerable=false)'])} |")
        if "correctness_on_answerable" in m and "correctness_on_answerable" in m_orig:
            a(f"| answerable correct rate | {m['correctness_on_answerable']['correct_rate']} | {m_orig['correctness_on_answerable']['correct_rate']} |")
    return "\n".join(L_) + "\n"


def evaluate(tag: str, outs: list[dict], meta: dict, use_judge: bool, mock: bool) -> dict:
    recs = L.load(corrected=True)
    verdicts = None
    if use_judge:
        print(f"judging {len(outs)} replies ...", flush=True)
        verdicts, jmeta = judge_outputs(outs, recs, tag, mock)
        meta.update(jmeta)
    else:  # a --no-judge rescore must not inherit judge metadata from an earlier run
        for k in [k for k in meta if k.startswith("judge_")]:
            meta.pop(k)
    m = score(outs, recs, verdicts)
    # original labels: the judge's correctness verdict used the corrected reference,
    # so only the label-only metrics are re-scored here
    m_orig = score(outs, L.load(corrected=False), None)
    if verdicts:
        orig = {r["id"]: r for r in L.load(corrected=False)}
        # re-derive refusal rate on original kb_answerable labels with the same verdicts
        m_orig = score(outs, list(orig.values()), {k: {**v, "correctness": "n/a"} for k, v in verdicts.items()})
        m_orig.pop("correctness_on_answerable", None)
    report = {"meta": meta, "metrics": m}
    (RESULTS / f"{tag}_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS / f"{tag}_report.md").write_text(render(tag, meta, m, m_orig), encoding="utf-8")
    print(f"wrote results/{tag}_report.md")
    return report


def compare(tags: list[str]) -> None:
    reps = {t: json.loads((RESULTS / f"{t}_report.json").read_text(encoding="utf-8")) for t in tags}
    rows = [
        ("model", lambda r: r["meta"]["model"]),
        ("provider calls / message", lambda r: r["metrics"]["provider_calls"]["per_message"]),
        ("cost / message (USD)", lambda r: f"{r['metrics']['cost']['per_message_usd']:.6f}"),
        ("cost / 1,000 messages (USD)", lambda r: f"{r['metrics']['cost']['per_message_usd'] * 1000:.2f}"),
        ("tokens / message", lambda r: r["metrics"]["cost"]["tokens_per_message"]),
        ("latency mean (s)", lambda r: r["metrics"]["latency_s"]["mean"]),
        ("latency p95 (s)", lambda r: r["metrics"]["latency_s"]["p95"]),
        ("replies fully grounded", lambda r: fmt_rate(r["metrics"].get("groundedness", {}).get("replies_fully_grounded"))),
        ("answers fully grounded (excl. refusals)", lambda r: fmt_rate(r["metrics"].get("groundedness", {}).get("answers_fully_grounded"))),
        ("claims supported", lambda r: fmt_rate(r["metrics"].get("groundedness", {}).get("claims_supported"))),
        ("claims contradicted", lambda r: r["metrics"].get("groundedness", {}).get("claims_contradicted", "n/a")),
        ("answerable: correct", lambda r: r["metrics"].get("correctness_on_answerable", {}).get("correct_rate", "n/a")),
        ("answerable: correct or partial", lambda r: r["metrics"].get("correctness_on_answerable", {}).get("correct_or_partial_rate", "n/a")),
        ("correct-refusal rate", lambda r: fmt_rate(r["metrics"]["refusal"]["correct_refusal_rate (kb_answerable=false)"])),
        ("false-refusal rate", lambda r: fmt_rate(r["metrics"]["refusal"]["false_refusal_rate (kb_answerable=true)"])),
        ("numeric grounding", lambda r: fmt_rate(r["metrics"]["numeric_grounding"])),
        ("script match", lambda r: fmt_rate(r["metrics"]["script_match"]["overall"])),
        ("retrieval recall", lambda r: r["metrics"]["retrieval_recall"]["overall"]),
    ]
    for f in ("name", "phone", "preferred_branch"):
        rows.append((f"{f} P / R / wrong", lambda r, f=f: f"{r['metrics']['leads'][f]['precision']} / {r['metrics']['leads'][f]['recall']} / {r['metrics']['leads'][f]['wrong_value']}"))
    out = ["# Before / after (same harness, corrected labels)\n", "| metric | " + " | ".join(tags) + " |",
           "|---|" + "---|" * len(tags)]
    for name, fn in rows:
        vals = []
        for t in tags:
            try:
                vals.append(str(fn(reps[t])))
            except (KeyError, TypeError):
                vals.append("n/a")
        out.append(f"| {name} | " + " | ".join(vals) + " |")
    unjudged = [t for t in tags if not reps[t]["meta"].get("judge_model")]
    if unjudged:
        out.append(f"\nn/a: {', '.join(unjudged)} not judged in this run (judge metrics need "
                   f"`python -m harness.run --rescore <tag>`; see NOTES.md §4). "
                   "Numeric grounding is the deterministic check and needs no judge.")
    name = "mock_COMPARISON.md" if any("mock-" in t for t in tags) else "COMPARISON.md"
    (RESULTS / name).write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))
    print(f"\nwrote results/{name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--system", choices=["engine", "baseline"])
    ap.add_argument("--context", choices=["retrieved", "full"], default="retrieved")
    ap.add_argument("--k", type=int, default=4, help="documents of context (retrieved mode)")
    ap.add_argument("--resume", action="store_true",
                    help="keep finished messages in an existing outputs file and run only the rest "
                         "(free-tier daily token caps can stop a run part-way)")
    ap.add_argument("--model", help="engine model override")
    ap.add_argument("--tag")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--rescore", metavar="TAG")
    ap.add_argument("--compare", nargs="+", metavar="TAG")
    ap.add_argument("--all", action="store_true", help="baseline + engine + comparison")
    args = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)

    if args.compare:
        return compare(args.compare)

    if args.rescore:
        outs = [json.loads(l) for l in (RESULTS / f"{args.rescore}_outputs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        meta = json.loads((RESULTS / f"{args.rescore}_report.json").read_text(encoding="utf-8"))["meta"]
        evaluate(args.rescore, outs, meta, not args.no_judge, args.mock)
        return

    # A mock run must never overwrite a paid run's results, so mock tags get a
    # "mock-" prefix; with --all, --tag is a prefix for both systems.
    prefix = (f"{args.tag}-" if args.all and args.tag else "") + ("mock-" if args.mock else "")
    if args.limit and not args.tag:  # a partial run must not replace the committed full-run results
        prefix += f"limit{args.limit}-"
    if args.all:
        jobs = [("baseline", f"{prefix}baseline"), ("engine", f"{prefix}engine")]
    else:
        tag = args.tag or ((f"limit{args.limit}-" if args.limit else "") + args.system)
        jobs = [(args.system, tag if not args.mock or (tag or "").startswith("mock") else f"mock-{tag}")]
    if not jobs[0][0]:
        ap.error("give --system, --all, --rescore or --compare")
    recs = L.load(corrected=True)
    if args.limit:
        recs = recs[: args.limit]
    for system_name, tag in jobs:
        from .systems import BaselineSystem, EngineSystem
        system = (BaselineSystem(args.mock) if system_name == "baseline"
                  else EngineSystem(args.mock, args.context, args.k, args.model))
        print(f"== {tag}: {system.name} / {system.model}", flush=True)
        meta = {"system": system.name, "model": system.model, "started": time.strftime("%Y-%m-%d %H:%M"),
                "index_build_s": system.index_build_s, "mock": args.mock, "k": args.k,
                "retrieval": getattr(system, "retrieval", None)}
        outs = run_system(system, recs, tag, args.resume)
        meta["notes"] = list(getattr(system, "notes", []))
        evaluate(tag, outs, meta, not args.no_judge, args.mock)
    if args.all:
        compare([t for _, t in jobs])


if __name__ == "__main__":
    sys.exit(main())
