"""Small text helpers shared by the answer cache and the demo model."""

from __future__ import annotations

import re
from typing import Literal

Language = Literal["en", "si", "ta"]

_WORD = re.compile(r"[^\W_]+", re.UNICODE)

_STOPWORD_TEXT = """
a about all also am an and any are as at be been being but by can could did do does for from
get give had has have hello her here hey hi him his how i if in into is it its just know let
like me my need now of on or our please s she show so some tell thank thanks that the their
them then there these they this to today up us was we were what when where which who whom why
will with would you your yours
"""

STOPWORDS = frozenset(_STOPWORD_TEXT.split())

# Each line is one idea: every word on it is treated as the first.
_SYNONYM_TEXT = """
wifi internet
cafeteria canteen restaurant food meal meals
payment pay paying paid
complaint complain complaining complaints
admission admit admitted
child children kid kids son daughter toddler baby newborn newborns
paediatrics pediatrics paediatrician pediatrician
orthopedics orthopaedics orthopedic bone bones broke broken fracture fractures
dermatology dermatologist rash mole moles
cardiology cardiologist heart
maternity pregnant pregnancy birth
icu intensive
laboratory lab
medicine medicines medication medications tablets
emergency er casualty
husband wife partner
"""
_CANONICAL = {
    word: line.split()[0] for line in _SYNONYM_TEXT.strip().splitlines() for word in line.split()
}


def language_of(text: str) -> Language:
    """Tell Sinhala and Tamil script from everything else, which is treated as English."""
    sinhala = len(re.findall(r"[\u0D80-\u0DFF]", text))
    tamil = len(re.findall(r"[\u0B80-\u0BFF]", text))
    if sinhala == tamil == 0:
        return "en"
    return "si" if sinhala >= tamil else "ta"


def words(text: str) -> list[str]:
    text = re.sub(r"\b(wi|x)-(fi|ray)", r"\1\2", text.lower())
    text = re.sub(r"\b\d+[ -]years?[ -]old\b", "child", text)
    return [match.group() for match in _WORD.finditer(text)]


def stem(word: str) -> str:
    """Strip common English endings. Crude, but enough to match "visits" and "visiting"."""
    for suffix in ("ations", "ation", "ings", "ing", "ions", "ion", "ies", "ers", "er", "ed", "es"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        word = word[:-1]
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


def content_words(text: str) -> frozenset[str]:
    """Return the stemmed words that carry the meaning of ``text``."""
    return frozenset(
        stem(_CANONICAL.get(word, word)) for word in words(text) if word not in STOPWORDS
    )
