"""Retrieval-only evaluation. No model calls, runs in under a second.

    python -m harness.retrieval_eval

Recall@k of the labelled source documents, by language mode, on:
  - the eval set (answerable items with kb_doc_ids, corrected labels)
  - harness/heldout_queries.jsonl: 36 queries written after the lexicon was
    frozen and committed before this script was first run on them
  - harness/heldout2_queries.jsonl: 24 paraphrase-heavy queries committed before
    the hybrid retriever was written. The hybrid configuration was chosen on the
    first two sets; four candidate configurations were also scored on this one
    during development, so it is "blind to tuning", not "never looked at".
with and without the Nepali query expansion, plus context size per message
compared with putting the whole KB in the prompt.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from pulse.llm import approx_tokens
from pulse.retrieval import Retriever, canonical_doc

from . import labels as L

ROOT = Path(__file__).resolve().parent.parent


def sets() -> dict[str, list[tuple[str, str, set[str]]]]:
    ev = [(r["message"], r["lang_mode"], {canonical_doc(d) for d in r["kb_doc_ids"]})
          for r in L.load(corrected=True) if r["kb_answerable"] is True and r["kb_doc_ids"]]
    ho = [(q["q"], q["mode"], set(q["gold"])) for q in
          (json.loads(l) for l in (ROOT / "harness" / "heldout_queries.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())]
    ho2 = [(q["q"], q["mode"], set(q["gold"])) for q in
           (json.loads(l) for l in (ROOT / "harness" / "heldout2_queries.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())]
    return {"eval set": ev, "held-out": ho, "held-out 2 (paraphrases)": ho2}


def evaluate(r: Retriever, items, k: int, docs: bool = False):
    full, anyhit, ctx = defaultdict(list), defaultdict(list), []
    misses = []
    for q, mode, gold in items:
        if docs:
            names = [d for d, _ in r.search_docs(q, k_docs=k)]
            got = set(names)
            ctx.append(sum(approx_tokens(r.doc_text(d)) for d in names))
        else:
            res = r.search(q, k=k)
            got = {c.doc for c, _ in res}
            ctx.append(sum(approx_tokens(c.text) for c, _ in res))
        full[mode].append(len(gold & got) / len(gold))
        anyhit[mode].append(bool(gold & got))
        if not gold & got:
            misses.append(q)
    return full, anyhit, sum(ctx) / len(ctx), misses


def main() -> None:
    out = ["# Retrieval evaluation (no model calls)\n"]
    bm25 = {e: Retriever(expand=e, dense=False) for e in (False, True)}
    hybrid = Retriever(expand=True, dense=True)
    full_kb = approx_tokens(bm25[True].full_text())
    modes = ("en", "ne_deva", "ne_latin", "mixed")

    def row(label, full, ctx):
        cells = [f"{sum(full[m]) / len(full[m]):.2f}" if full.get(m) else "-" for m in modes]
        allv = [x for v in full.values() for x in v]
        return f"| {label} | " + " | ".join(cells) + f" | {sum(allv) / len(allv):.2f} | {ctx:.0f} |"

    for name, items in sets().items():
        out.append(f"## {name} ({len(items)} queries)\n")
        out.append("| config | en | ne_deva | ne_latin | mixed | all | ctx tokens/msg |\n|---|---|---|---|---|---|---|")
        for expand in (False, True):
            for k in (3, 5):
                full, _, ctx, _ = evaluate(bm25[expand], items, k)
                out.append(row(f"BM25 sections k={k} {'+ expansion' if expand else 'no expansion'}", full, ctx))
        full, _, ctx, misses = evaluate(bm25[True], items, 4, docs=True)
        out.append(row("**BM25 + expansion, whole docs top 4 (engine default)**", full, ctx))
        if hybrid.dense is not None:
            full, _, ctx, _ = evaluate(hybrid, items, 4, docs=True)
            out.append(row("hybrid: BM25 top 3 + embedding top 1, whole docs (RETRIEVAL_DENSE=1)", full, ctx))
        present = {m for _, m, _ in items}
        out.append("| whole English KB in prompt | " + " | ".join("1.00" if m in present else "-" for m in modes)
                   + f" | 1.00 | {full_kb} |")
        out.append(f"\nEngine default: no gold doc retrieved for {misses or 'none'}\n")
    out.append(f"Hybrid row: {hybrid.mode}. Token counts are estimates (1 token ~ 4 Latin chars / "
               "1.5 Devanagari chars); the live runs report the provider's own counts.")
    text = "\n".join(out) + "\n"
    (ROOT / "results" / "retrieval_eval.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
