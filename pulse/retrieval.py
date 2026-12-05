"""Retrieval over the knowledge base: BM25 with Nepali query expansion (default),
and an optional hybrid mode (RETRIEVAL_DENSE=1) that fills one slot from a LOCAL
static multilingual embedding model.

The committed end-to-end eval run uses BM25. The hybrid mode was measured on
retrieval only (results/retrieval_eval.md, no model calls); its end-to-end run did
not fit the free-tier quota before submission, so it is not the default.

Why hybrid: BM25 misses paraphrases that share no words with the KB ("hand my
membership over" vs "transfer", "put my plan on hold" vs "freeze"). On a blind
held-out set (harness/heldout2_queries.jsonl, committed before this change)
BM25 alone found the labelled doc for 0.71 of queries; BM25 top-3 + embedding
top-1 finds 0.83 at the same context size. The configuration was chosen on the
eval set and the first held-out set only (see results/retrieval_eval.md).

Why this embedding model: potion-multilingual-128M is a static (lookup-table)
model run locally through fastembed. No provider call per message, no GPU, no
vendor index to keep in sync: the index builds in ~10 ms and a query embeds in
~0.1 ms, so it is rebuilt on every KB upload like the BM25 index. If fastembed
is not installed the retriever falls back to BM25 alone and says so.

Nepali documents (kb/*-ne.md) are translations of English documents. By default
only the English side is indexed: every fact in a Nepali doc is also in its
English twin (checked by `python -m harness.audit`), and Devanagari costs
roughly 3-4x more tokens per fact. The model writes the Nepali reply itself.
"""

from __future__ import annotations

import math
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .leads import TOKEN
from .lexicon import expand_token

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "kb"

# Nepali doc -> English doc carrying the same policy.
NE_TWINS = {
    "05-mulya-suchi-ne.md": "04-membership-pricing.md",
    "06-samaya-ne.md": "03-opening-hours.md",
    "08-nishulka-parikshan-ne.md": "07-free-trial.md",
    "12-vyaktigat-prashikshan-ne.md": "11-personal-training.md",
    "14-bhuktani-ne.md": "13-payment-methods.md",
    "17-rad-ra-firta-ne.md": "16-cancellation-refund.md",
    "23-mahila-samaya-ne.md": "22-women-only-hours.md",
}

_STOP = set("""a an the is are was were be been do does did can could would should will i you we
our your my me it its of to in on at for and or but with from by as this that there here what which
who how when where why any all have has had not no yes please hi hello thanks thank about if so than
then per one""".split())


def _stem(w: str) -> str:
    """Porter step 1a plus -ing, enough for this KB's plurals."""
    if not w.isascii() or len(w) <= 3:
        return w
    if w.endswith("ing") and len(w) >= 7:
        return w[:-3]
    for suf, rep in (("sses", "ss"), ("ches", "ch"), ("shes", "sh"), ("xes", "x"), ("ies", "y")):
        if w.endswith(suf):
            return w[: -len(suf)] + rep
    if w.endswith("s") and not w.endswith("ss") and not w.endswith("us"):
        return w[:-1]
    return w


def tokenize(text: str) -> list[str]:
    return [_stem(t.lower()) for t in TOKEN.findall(text) if t.lower() not in _STOP]


def expand_query(text: str) -> list[str]:
    """Original tokens plus English expansions of Nepali words."""
    out = []
    for raw in TOKEN.findall(text):
        low = raw.lower()
        if low in _STOP:
            continue
        out.append(_stem(low))
        exp = expand_token(raw)
        if exp:
            out.extend(_stem(w) for w in exp.split())
    return out


@dataclass
class Chunk:
    doc: str
    section: str
    text: str
    tokens: list[str]


def load_chunks(include_nepali: bool = False) -> list[Chunk]:
    chunks = []
    for path in sorted(KB_DIR.glob("*.md")):
        if path.name.endswith("-ne.md") and not include_nepali:
            continue
        text = path.read_text(encoding="utf-8").strip()
        title = text.splitlines()[0].lstrip("# ").strip()
        parts = re.split(r"\n(?=## )", text)
        # Docs without sub-sections stay whole. The title is repeated into every
        # section so "Thamel" under "# Parking" still matches a parking query.
        for i, part in enumerate(parts):
            body = part if i == 0 else f"# {title}\n{part}"
            heading = title if i == 0 else part.splitlines()[0].lstrip("# ").strip()
            if i == 0 and len(parts) > 1 and not any(l.strip() for l in part.splitlines()[1:]):
                continue  # bare title: it is repeated into every section anyway
            chunks.append(Chunk(path.name, heading, body, tokenize(body)))
    return chunks


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.2, b: float = 0.6) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.avgdl = sum(len(c.tokens) for c in chunks) / len(chunks)
        df = Counter(t for c in chunks for t in set(c.tokens))
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(c.tokens) for c in chunks]

    def score(self, query_tokens: list[str]) -> list[float]:
        q = Counter(query_tokens)
        scores = []
        for c, tf in zip(self.chunks, self.tf):
            dl = len(c.tokens)
            s = 0.0
            for t, qn in q.items():
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl)) * min(qn, 2)
            scores.append(s)
        return scores


DENSE_MODEL = "minishlab/potion-multilingual-128M"


def gloss(query: str) -> str:
    """The query plus the lexicon's English glosses, for the embedding model."""
    ex = [e for e in (expand_token(t) for t in TOKEN.findall(query)) if e]
    return f"{query} ({' '.join(ex)})" if ex else query


class DenseIndex:
    def __init__(self, chunks: list[Chunk], model: str = DENSE_MODEL) -> None:
        import numpy as np
        from fastembed import TextEmbedding

        self.np = np
        self.chunks = chunks
        self.model = TextEmbedding(model)
        m = np.array(list(self.model.embed([c.text for c in chunks])))
        self.matrix = m / np.linalg.norm(m, axis=1, keepdims=True)

    def rank_docs(self, query: str) -> list[str]:
        v = self.np.array(list(self.model.embed([gloss(query)])))[0]
        v = v / self.np.linalg.norm(v)
        best: dict[str, float] = {}
        for c, s in zip(self.chunks, self.matrix @ v):
            best[c.doc] = max(best.get(c.doc, -1.0), float(s))
        return [d for d, _ in sorted(best.items(), key=lambda x: -x[1])]


class Retriever:
    def __init__(self, include_nepali: bool = False, expand: bool = True, dense: bool | None = None) -> None:
        self.chunks = load_chunks(include_nepali)
        self.index = BM25(self.chunks)
        self.expand = expand
        if dense is None:
            dense = os.environ.get("RETRIEVAL_DENSE", "0") == "1"
        self.dense = None
        self.mode = "bm25"
        if dense:
            try:
                self.dense = DenseIndex(self.chunks)
                self.mode = f"hybrid (bm25 + {DENSE_MODEL})"
            except ImportError:
                print("retrieval: fastembed not installed, using BM25 only", file=sys.stderr)

    def search(self, query: str, k: int = 5, min_ratio: float = 0.25) -> list[tuple[Chunk, float]]:
        toks = expand_query(query) if self.expand else tokenize(query)
        scores = self.index.score(toks)
        ranked = sorted(zip(self.chunks, scores), key=lambda x: -x[1])
        if not ranked or ranked[0][1] <= 0:
            return []
        top = ranked[0][1]
        # drop the long tail of weak matches: they cost tokens and invite the
        # model to answer from something irrelevant
        return [(c, s) for c, s in ranked[:k] if s >= top * min_ratio]

    def search_docs(self, query: str, k_docs: int = 4, min_ratio: float = 0.0) -> list[tuple[str, float]]:
        """Rank sections, return whole DOCUMENTS (by their best section).

        Section-level context failed on kb/04: a "Premium at Jhamsikhel" query
        pulled the surcharge section but not the plan table that holds the base
        price, so the model said it did not know. Every KB doc is under ~900
        tokens, so sending whole docs costs little and keeps tables together.
        """
        toks = expand_query(query) if self.expand else tokenize(query)
        best: dict[str, float] = {}
        for c, s in zip(self.chunks, self.index.score(toks)):
            best[c.doc] = max(best.get(c.doc, 0.0), s)
        ranked = sorted(best.items(), key=lambda x: -x[1])
        if not ranked or ranked[0][1] <= 0:
            ranked = []
        if self.dense is None:  # BM25 only: the default
            top = ranked[0][1] if ranked else 0.0
            return [(d, s) for d, s in ranked[:k_docs] if s >= top * min_ratio]
        ranked = [(d, s) for d, s in ranked if s > 0 and s >= ranked[0][1] * min_ratio]
        # Hybrid: BM25 keeps k-1 slots (it is precise on the KB's own words);
        # the embedding ranking fills the rest (it catches paraphrases). Score 0.0
        # marks a slot that BM25 did not choose.
        out = ranked[: k_docs - 1]
        have = {d for d, _ in out}
        for d in self.dense.rank_docs(query):
            if len(out) >= k_docs:
                break
            if d not in have:
                out.append((d, 0.0))
                have.add(d)
        return out

    def doc_text(self, name: str) -> str:
        return (KB_DIR / name).read_text(encoding="utf-8").strip()

    def full_text(self) -> str:
        names = sorted({c.doc for c in self.chunks})
        return "\n\n".join(f"[{n}]\n" + (KB_DIR / n).read_text(encoding="utf-8").strip() for n in names)


def canonical_doc(name: str) -> str:
    return NE_TWINS.get(name, name)
