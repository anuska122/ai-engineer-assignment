"""Deterministic lead-field extraction: name, phone, preferred_branch.

No model is used here. The fields are short, the formats are closed (a phone is
10 digits starting 97/98, a branch is one of three names), and a wrong phone
number is worse than a missing one, so every extractor is built to say nothing
rather than guess.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .text import edit_distance, fold_roman, to_ascii_digits

ROOT = Path(__file__).resolve().parent.parent
PROFILE = json.loads((ROOT / "business_profile.json").read_text(encoding="utf-8"))

# One token pattern for everything. \w splits Devanagari at vowel signs, so it
# cannot be used on this text.
TOKEN = re.compile(r"[ऀ-ॣॱ-ॿ]+|[A-Za-z]+|\d+")

MOBILE = re.compile(r"^9[78]\d{8}$")
LANDLINE = re.compile(r"^01\d{7}$")


def normalise_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", to_ascii_digits(raw))
    if len(digits) == 13 and digits.startswith("977"):
        digits = digits[3:]
    return digits


BUSINESS_NUMBERS = {normalise_phone(n) for n in PROFILE["business_contact_numbers"]}

# Digit words. Romanised forms are folded with fold_roman before lookup, so
# "chha"/"cha", "aath"/"ath", "paanch"/"panch" all land on the same key.
_NUM_WORDS_RAW = {
    "0": ["zero", "oh", "sunya", "shunya", "sunna", "शून्य", "सुन्य"],
    "1": ["one", "ek", "एक"],
    "2": ["two", "dui", "do", "duii", "दुई", "दुइ"],
    "3": ["three", "tin", "teen", "तीन", "तिन"],
    "4": ["four", "char", "chaar", "चार"],
    "5": ["five", "panch", "paanch", "पाँच", "पाच", "पांच"],
    "6": ["six", "chha", "cha", "chhe", "छ"],
    "7": ["seven", "sat", "saat", "सात"],
    "8": ["eight", "ath", "aath", "आठ"],
    "9": ["nine", "nau", "nou", "नौ"],
}
NUM_WORDS: dict[str, str] = {}
for _d, _ws in _NUM_WORDS_RAW.items():
    for _w in _ws:
        NUM_WORDS[_w if not _w.isascii() else fold_roman(_w)] = _d

# A number that follows one of these is an identifier, not a phone.
_ID_CONTEXT = re.compile(
    r"((order|invoice|txn|transaction|ref|reference|receipt|booking)(\W{0,3}(no|number|id|#))?"
    r"|member(ship)?\W{0,3}(no|number|id)|\bid"
    r"|सदस्यता\s*नम्बर|अर्डर)\W{0,6}$",
    re.IGNORECASE,
)


@dataclass
class Leads:
    name: str | None = None
    phone: str | None = None
    preferred_branch: str | None = None
    spans: list[tuple[int, int]] = field(default_factory=list)  # where they were found

    def as_dict(self) -> dict:
        return {"name": self.name, "phone": self.phone, "preferred_branch": self.preferred_branch}


# --------------------------------------------------------------------------- phone

def _valid_phone(digits: str) -> bool:
    return bool(MOBILE.match(digits) or LANDLINE.match(digits)) and digits not in BUSINESS_NUMBERS


def _digit_runs(text: str) -> list[list[tuple[str, int, int]]]:
    """Runs of digit tokens / digit words separated only by non-letters
    (spaces, dashes, dots, emoji). Each item is (digits, start, end)."""
    runs: list[list[tuple[str, int, int]]] = []
    cur: list[tuple[str, int, int]] = []
    last_end = 0
    for m in TOKEN.finditer(text):
        tok = m.group()
        gap = text[last_end:m.start()]
        if tok.isdigit():
            val = tok
        else:
            key = tok if not tok.isascii() else fold_roman(tok)
            val = NUM_WORDS.get(key)
        # a gap containing a letter we did not tokenise (rare) breaks the run
        if cur and (val is None or re.search(r"[A-Za-zऀ-ॿ]", gap)):
            runs.append(cur)
            cur = []
        if val is not None:
            cur.append((val, m.start(), m.end()))
        last_end = m.end()
    if cur:
        runs.append(cur)
    return runs


def extract_phone(text: str, exclude: set[str] = frozenset()) -> tuple[str | None, tuple[int, int] | None]:
    text = to_ascii_digits(text)
    for run in _digit_runs(text):
        # Try every contiguous sub-run; prefer the one using the most tokens
        # (so "nau aath ... sat" wins over a fragment), then the earliest.
        best = None
        for i in range(len(run)):
            for j in range(i + 1, len(run) + 1):
                sub = run[i:j]
                digits = normalise_phone("".join(t[0] for t in sub))
                if not _valid_phone(digits) or digits in exclude:
                    continue
                # a digit word alone at the edge of a real number ("... cha")
                # never extends the run, so require digits or >=5 word tokens
                if not any(t[0] == text[t[1]:t[2]] for t in sub) and len(sub) < 5:
                    continue
                key = (j - i, -i)
                if best is None or key > best[0]:
                    best = (key, digits, (sub[0][1], sub[-1][2]))
        if best:
            start = best[2][0]
            if _ID_CONTEXT.search(text[max(0, start - 30):start]):
                continue
            return best[1], best[2]
    return None, None


# --------------------------------------------------------------------------- branch

BRANCHES = PROFILE["lead_fields"][2]["allowed_values"]  # Thamel, Baluwatar, Jhamsikhel
_BRANCH_ALIASES = {
    "Thamel": ["thamel", "thamal", "themel", "थमेल", "ठमेल"],
    "Baluwatar": ["baluwatar", "baluatar", "baluwatar", "balwatar", "baluwatr", "बालुवाटार", "बालुवाटर", "बaluwatar"],
    "Jhamsikhel": ["jhamsikhel", "jhamshikhel", "jhamsikel", "jhamsikhyal", "jhamsekhel", "झम्सिखेल", "झमसिखेल", "झाम्सिखेल"],
}


def _branch_of_token(tok: str) -> str | None:
    low = tok.lower()
    for canon, aliases in _BRANCH_ALIASES.items():
        for a in aliases:
            if low == a or (not a.isascii() and low.startswith(a)):  # थमेलमा -> थमेल + मा
                return canon
    if tok.isascii() and len(low) >= 5:
        f = fold_roman(low)
        for canon, aliases in _BRANCH_ALIASES.items():
            for a in aliases:
                if a.isascii() and (f == fold_roman(a) or edit_distance(f, fold_roman(a), 2) <= (1 if len(a) < 8 else 2)):
                    return canon
            # "thamelma", "baluwatarko": romanised postpositions glued on
            for a in aliases:
                if a.isascii() and low.startswith(a) and len(low) - len(a) <= 3:
                    return canon
    return None


def extract_branch(text: str) -> tuple[str | None, list[tuple[int, int]]]:
    found: dict[str, list[tuple[int, int]]] = {}
    for m in TOKEN.finditer(text):
        b = _branch_of_token(m.group())
        if b:
            found.setdefault(b, []).append((m.start(), m.end()))
    if len(found) == 1:  # two different branches named: not a preference we can state
        (b, spans), = found.items()
        return b, spans
    return None, [s for spans in found.values() for s in spans]


# --------------------------------------------------------------------------- name

_NOT_NAMES = {
    "looking", "interested", "moving", "here", "a", "an", "the", "new", "not", "from",
    "member", "student", "calling", "writing", "asking", "planning", "going", "trying",
    "sorry", "fine", "ok", "okay", "good", "back", "just", "also", "still", "very",
    "basic", "plus", "premium", "sir", "madam", "maam", "hello", "hi", "namaste",
}
_EN_NAME = re.compile(
    r"\b(?i:my name is|my name's|name is|this is|i am|i'm|im)\s+"
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"
)
_ROMAN_NAME = re.compile(
    r"\b(?:mero\s+naam|mero\s+nam|mero\s+name|naam|my\s+naam)\s+"
    r"([A-Za-z]+(?:\s+[A-Za-z]+){0,2}?)\s+(?:ho|hun|hoo|ho\.)\b",
    re.IGNORECASE,
)
_DEVA_NAME = re.compile(r"मेरो\s+नाम\s+([ऀ-ॣॱ-ॿ]+(?:\s+[ऀ-ॣॱ-ॿ]+){0,2}?)\s*(?:हो\b|हो।|।|,|$)")
_DEVA_NAME2 = re.compile(r"(?:^|\s)म\s+([ऀ-ॣॱ-ॿ]+(?:\s+[ऀ-ॣॱ-ॿ]+)?)\s+हुँ")


def _clean_name(raw: str) -> str | None:
    words = raw.split()
    while words and words[-1].lower() in _NOT_NAMES | {"ho", "हो"}:
        words.pop()
    if not words or words[0].lower() in _NOT_NAMES:
        return None
    if any(_branch_of_token(w) for w in words):
        return None
    if any(ch.isdigit() for ch in raw):
        return None
    return " ".join(words)


def extract_name(text: str) -> tuple[str | None, tuple[int, int] | None]:
    for pat in (_DEVA_NAME, _DEVA_NAME2, _ROMAN_NAME, _EN_NAME):
        m = pat.search(text)
        if m:
            name = _clean_name(m.group(1))
            if name:
                return name, m.span(1)
    return None, None


# --------------------------------------------------------------------------- all

def extract_leads(message: str, history: list[dict] | None = None) -> Leads:
    """Extract from the customer's current message only.

    Numbers that already appeared in a bot turn are excluded: if the bot told the
    customer our WhatsApp number and the customer repeats it back, that is an
    echo, not a lead (eval item c040 is built around exactly this).
    """
    echoed: set[str] = set()
    for turn in history or []:
        if turn.get("role") == "bot":
            for run in _digit_runs(to_ascii_digits(turn["text"])):
                # every contiguous sub-run, not just the whole run: "9841234567 (4 hours)"
                # must register 9841234567, not 98412345674
                for i in range(len(run)):
                    for j in range(i + 1, len(run) + 1):
                        echoed.add(normalise_phone("".join(t[0] for t in run[i:j])))
    out = Leads()
    out.phone, pspan = extract_phone(message, exclude=echoed)
    out.name, nspan = extract_name(message)
    out.preferred_branch, bspans = extract_branch(message)
    out.spans = [s for s in (pspan, nspan) if s] + bspans
    return out
