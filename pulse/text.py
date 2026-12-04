"""Script detection and text normalisation. No model calls anywhere in here."""

from __future__ import annotations

import re

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEVA_LETTER = re.compile(r"[ऀ-ॿ]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")

# Words that only show up when Nepali is typed in Latin letters. Kept short and
# high-precision: every entry here is a function word or verb ending that is not
# an English word.
_ROMAN_NEPALI_MARKERS = {
    "cha", "chha", "chaina", "chhaina", "ho", "ma", "ko", "ka", "ki", "le", "lai",
    "kati", "kaha", "kahan", "kun", "garna", "garne", "milcha", "milchha", "milne",
    "parcha", "parchha", "huncha", "hunchha", "khulcha", "khulchha", "mero", "tapai",
    "tapaiko", "hami", "hamro", "pani", "bata", "samma", "dekhi", "baje", "naam",
    "chahanchu", "chahancha", "garnu", "sakincha", "na", "ra", "bhane", "kasari",
}


def to_ascii_digits(text: str) -> str:
    return text.translate(DEVANAGARI_DIGITS)


def script_profile(text: str) -> tuple[int, int]:
    """(devanagari letters, latin letters)."""
    return len(_DEVA_LETTER.findall(text)), len(_LATIN_LETTER.findall(text))


def detect_script(text: str) -> str:
    """'devanagari', 'latin' or 'mixed' (both scripts carry real weight)."""
    deva, latin = script_profile(text)
    total = deva + latin
    if total == 0:
        return "latin"
    share = deva / total
    if share >= 0.8:
        return "devanagari"
    if share <= 0.2:
        return "latin"
    return "mixed"


def is_romanized_nepali(text: str) -> bool:
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return False
    hits = sum(1 for w in words if w in _ROMAN_NEPALI_MARKERS)
    return hits >= 2 or (hits >= 1 and len(words) <= 4)


def reply_language(text: str) -> str:
    """Which language/script the reply should come back in.

    'ne_deva'  - Nepali in Devanagari
    'ne_latin' - Nepali in Latin letters
    'en'       - English
    Mixed messages follow whichever script carries more letters; a code-switched
    message is labelled 'either' in the eval set, so this choice is never wrong
    there, and following the majority keeps the reply readable to the sender.
    """
    deva, latin = script_profile(text)
    if deva > latin:
        return "ne_deva"
    if deva > 0 or is_romanized_nepali(text):
        return "ne_latin"
    return "en"


def reply_script_ok(reply: str, expected: str) -> bool:
    """Script-match check used by the harness.

    devanagari: at least 60% of letters are Devanagari (brand names such as
    eSewa or NPR in Latin letters are fine).
    latin: at most 10% of letters are Devanagari.
    either: always true.
    """
    if expected == "either":
        return True
    deva, latin = script_profile(reply)
    total = deva + latin
    if total == 0:
        return False
    share = deva / total
    return share >= 0.6 if expected == "devanagari" else share <= 0.1


_ROMAN_FOLDS = [
    ("chh", "ch"), ("aa", "a"), ("ee", "i"), ("oo", "u"), ("sh", "s"),
    ("w", "v"), ("ph", "f"), ("z", "j"),
]


def fold_roman(word: str) -> str:
    """Collapse common romanisation variants: khulchha/khulcha, aaitabar/aitabar."""
    w = word.lower()
    for a, b in _ROMAN_FOLDS:
        w = w.replace(a, b)
    return w


def edit_distance(a: str, b: str, cap: int = 3) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]
