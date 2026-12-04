"""Section-level BM25 over the knowledge base, with Nepali query expansion.

No embeddings, so no provider call per message and no index to keep in sync
with a vendor. The KB is 25 short markdown files; the index builds in a few
milliseconds and is rebuilt whenever the tenant uploads a document.

Nepali documents (kb/*-ne.md) are translations of English documents. By default
only the English side is indexed: every fact in a Nepali doc is also in its
English twin (checked by `python -m harness.audit`), and Devanagari costs
roughly 3-4x more tokens per fact. The model writes the Nepali reply itself.
"""

from __future__ import annotations

import math
import re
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


class Retriever:
    def __init__(self, include_nepali: bool = False, expand: bool = True) -> None:
        self.chunks = load_chunks(include_nepali)
        self.index = BM25(self.chunks)
        self.expand = expand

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
            return []
        top = ranked[0][1]
        return [(d, s) for d, s in ranked[:k_docs] if s >= top * min_ratio]

    def doc_text(self, name: str) -> str:
        return (KB_DIR / name).read_text(encoding="utf-8").strip()

    def full_text(self) -> str:
        names = sorted({c.doc for c in self.chunks})
        return "\n\n".join(f"[{n}]\n" + (KB_DIR / n).read_text(encoding="utf-8").strip() for n in names)


def canonical_doc(name: str) -> str:
    return NE_TWINS.get(name, name)
