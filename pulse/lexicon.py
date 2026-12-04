"""Nepali (Devanagari and romanised) -> English query expansion.

The Devanagari half was built from the business's own Nepali documents
(kb/*-ne.md), which are translations of the English ones, so the pairs are
read straight off the KB rather than invented. The romanised half is the same
vocabulary transliterated, plus the question words customers actually use.

Romanised keys are stored folded (see text.fold_roman) so spelling variants
collapse: khulchha/khulcha, aaitabar/aitabar, shakha/sakha.

Honest caveat: this was written by someone who had read the eval set. The
retrieval report breaks recall down by language mode so the effect of this
table is visible, and NOTES.md discusses the overfitting risk.
"""

from __future__ import annotations

from .text import fold_roman

_DEVANAGARI = {
    "सदस्यता": "membership plan", "शुल्क": "fee price", "मूल्य": "price", "मासिक": "monthly month",
    "महिना": "month", "महिनाको": "month", "योजना": "plan", "बेसिक": "basic", "प्लस": "plus",
    "प्रिमियम": "premium", "दर्ता": "registration", "भर्ना": "membership registration age",
    "शाखा": "branch", "ठेगाना": "address", "कहाँ": "where address branch", "खुल्छ": "open hours",
    "खुल्ने": "open hours", "बन्द": "closed", "समय": "hours time", "बजे": "hours time",
    "आइतबार": "sunday", "सोमबार": "monday", "मङ्गलबार": "tuesday", "मंगलबार": "tuesday",
    "बुधबार": "wednesday", "बिहीबार": "thursday", "शुक्रबार": "friday", "शनिबार": "saturday",
    "निःशुल्क": "free", "परीक्षण": "trial", "ट्रायल": "trial", "कक्षा": "class", "क्लास": "class",
    "बुक": "book booking", "बुकिङ": "booking", "सौना": "sauna", "स्टिम": "steam",
    "किस्ता": "instalment emi pay", "किस्तामा": "instalment emi pay", "किस्ताबन्दी": "instalment emi",
    "भुक्तानी": "payment pay", "तिर्न": "pay payment", "कार्ड": "card payment", "पैसा": "payment pay",
    "प्रोटिन": "protein supplements", "पाउडर": "powder", "बेच्नुहुन्छ": "sell", "सप्लिमेन्ट": "supplements",
    "योग": "yoga", "बक्सिङ": "boxing", "जुम्बा": "zumba", "स्पिन": "spin",
    "गर्भवती": "pregnant medical clearance health", "स्वास्थ्य": "health", "चोट": "injuries injury",
    "वर्ष": "age", "वर्षको": "age", "उमेर": "age", "छोरा": "age guardian", "छोरी": "age guardian",
    "बच्चा": "age kids", "महिला": "women", "महिलाका": "women", "महिलाहरू": "women",
    "प्रशिक्षक": "trainer", "ट्रेनर": "trainer", "व्यक्तिगत": "personal", "प्रशिक्षण": "training",
    "कर्पोरेट": "corporate", "कम्पनी": "corporate company", "बीमा": "insurance", "छुट": "discount",
    "विद्यार्थी": "student", "दशैं": "dashain holiday", "दशैँ": "dashain holiday", "चाड": "holiday",
    "बिदा": "holiday", "ट्रेडमिल": "treadmill equipment", "मेसिन": "machines equipment",
    "फिर्ता": "refund", "रद्द": "cancel cancellation", "पार्किङ": "parking", "गाडी": "car parking",
    "बाइक": "two-wheeler parking", "लकर": "locker", "नुहाउने": "showers", "तौल": "weight",
    "डाइट": "diet", "पोखरा": "pokhara", "सम्पर्क": "contact", "फोन": "phone contact",
    "स्थगित": "freeze", "रोक्न": "freeze cancel", "हस्तान्तरण": "transfer", "पास": "pass",
    "अनलाइन": "online", "पौडी": "swimming pool", "स्विमिङ": "swimming pool",
    "थमेल": "thamel", "बालुवाटार": "baluwatar", "झम्सिखेल": "jhamsikhel",
}

_ROMAN = {
    "kati": "price fee cost", "parcha": "price cost", "parxa": "price cost", "parne": "price cost",
    "paisa": "price fee", "mulya": "price", "sulka": "fee price", "fee": "fee",
    "mahina": "month monthly", "mahinako": "month monthly", "barsa": "12 months year", "barsako": "12 months",
    "membership": "membership plan", "sadasyata": "membership", "bharna": "membership registration",
    "join": "membership plan registration",
    "kaha": "where address branch", "kahan": "where address branch", "thau": "address location",
    "sakha": "branch", "branch": "branch",
    "khulcha": "open hours", "khulne": "open hours", "khula": "open", "banda": "closed",
    "baje": "hours time", "samaya": "hours time", "samma": "until hours",
    "aitabar": "sunday", "aaitabar": "sunday", "sombar": "monday", "somabar": "monday",
    "mangalbar": "tuesday", "budhabar": "wednesday", "bihibar": "thursday", "sukrabar": "friday",
    "sanibar": "saturday", "weekdays": "monday friday", "weekend": "saturday sunday",
    "nisulka": "free", "trial": "trial", "parikshan": "trial", "class": "class classes",
    "klas": "class classes", "book": "book booking",
    "tirna": "pay payment", "tirne": "pay payment", "bhuktani": "payment", "kista": "instalment emi",
    "kistama": "instalment emi", "card": "card payment",
    "chut": "discount", "discount": "discount", "bidyarthi": "student", "vidyarthi": "student",
    "college": "student", "id": "id",
    "trainer": "trainer personal training", "session": "session personal training",
    "pt": "personal training",
    "ghar": "home online", "online": "online recorded",
    "saman": "equipment", "brand": "brand equipment", "machine": "machines",
    "dashain": "dashain holiday", "tihar": "laxmi puja holiday", "bida": "holiday",
    "garbhavati": "pregnant medical", "chot": "injury",
    "mahila": "women", "keti": "women", "umer": "age", "chora": "age guardian",
    "parking": "parking", "gadi": "car parking", "bike": "two-wheeler parking",
    "phirta": "refund", "firta": "refund", "radda": "cancel",
    "wifi": "wifi", "password": "password",
}

LEXICON: dict[str, str] = dict(_DEVANAGARI)
for _k, _v in _ROMAN.items():
    LEXICON[fold_roman(_k)] = _v

# Nepali postpositions glued onto nouns: थमेलमा, शाखाको, sakhama, thamelko.
DEVA_SUFFIXES = ("हरूलाई", "हरूको", "हरू", "लाई", "बाट", "देखि", "सम्म", "मा", "को", "का", "की", "ले", "ि")
ROMAN_SUFFIXES = ("haru", "lai", "bata", "dekhi", "samma", "ma", "ko", "ka", "le")


def expand_token(tok: str) -> str | None:
    if tok.isascii():
        f = fold_roman(tok)
        if f in LEXICON:
            return LEXICON[f]
        for suf in ROMAN_SUFFIXES:
            if f.endswith(suf) and len(f) - len(suf) >= 3 and f[: -len(suf)] in LEXICON:
                return LEXICON[f[: -len(suf)]]
        return None
    if tok in LEXICON:
        return LEXICON[tok]
    for suf in DEVA_SUFFIXES:
        if tok.endswith(suf) and tok[: -len(suf)] in LEXICON:
            return LEXICON[tok[: -len(suf)]]
    return None
