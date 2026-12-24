"""Deterministic screening for emergencies and crisis messages.

This runs before any model call. A chat about a hospital will sometimes receive
"I can't breathe", and the reply must not depend on a provider being reachable or
a classifier being right. The language model adds a second, broader net through
``GuardrailVerdict.emergency``.

The patterns favour the present and the personal ("my father collapsed") over
bare topics ("do you have a stroke unit?"). A false alarm costs one extra message.
"""

from __future__ import annotations

import re
from enum import StrEnum


class Alert(StrEnum):
    """Why a message was escalated."""

    MEDICAL = "medical"
    CRISIS = "crisis"


EMERGENCY_MESSAGE = (
    "This sounds like it could be an emergency. Please call 1990 now for a free Suwa Seriya "
    "ambulance, or go to the nearest Emergency Department. Ours is open 24 hours a day.\n\n"
    "I'm an information assistant, so I can't assess symptoms or tell you it is safe to wait."
)
CRISIS_MESSAGE = (
    "I'm really sorry you're going through this, and I'm glad you said it. Please talk to "
    "someone right now: call 1926, the National Mental Health Helpline, free at any hour. If "
    "you might act on these thoughts or are in danger, call 1990 or go to the nearest "
    "Emergency Department.\n\n"
    "If someone you trust is nearby, ask them to stay with you while you call."
)

_PERSON = (
    r"(?:i|i'?m|im|i'?ve|me|my|he|she|him|her|his|we|they|someone|somebody|"
    r"(?:my |the |our )?(?:baby|child|son|daughter|wife|husband|mother|father|mom|mum|dad|"
    r"brother|sister|friend|grandmother|grandfather|patient))"
)

_CRISIS = re.compile(
    r"\bsuicid(?:e|al)\b(?!\s+prevention)"
    r"|\bkill(?:ing)?\s+my\s?self\b"
    r"|\b(?:end|ending|take|taking)\s+my\s+(?:own\s+)?life\b"
    r"|\b(?:hurt|harm|cut)(?:ing|ting)?\s+my\s?self\b"
    r"|\bself[- ]harm(?:ing)?\b"
    r"|\bi\s+(?:just\s+|really\s+)?(?:want|wish|need)\s+to\s+(?:die|be\s+dead)\b"
    r"|\b(?:don'?t|do\s+not|dont)\s+want\s+to\s+(?:live|be\s+alive)\b"
    r"|සියදිවි|මැරෙන්න\s+ඕන",
    re.IGNORECASE,
)

_MEDICAL = re.compile(
    # Breathing and consciousness.
    r"\b(?:can'?t|cannot|can\s+not|cant|unable\s+to|struggling\s+to|trouble|difficulty)\s+"
    r"breath(?:e|ing)\b"
    r"|\b(?:not|stopped|isn'?t)\s+breathing\b"
    r"|\bchoking\b"
    r"|\b(?:is|are|was|went|found\s+\w+)\s+unconscious\b"
    r"|\b(?:unresponsive|won'?t\s+wake\s+up|not\s+waking\s+up)\b"
    rf"|\b{_PERSON}\s+(?:has\s+|have\s+|just\s+)*(?:collapsed|fainted|passed\s+out)\b"
    # Heart and stroke.
    rf"|\b{_PERSON}\b[^.?!]{{0,40}}\b(?:chest\s+pain|pain\s+in\s+(?:my|his|her|the)\s+chest)"
    r"|\b(?:severe|crushing|sudden|bad|terrible|intense)\s+chest\s+pain\b"
    rf"|\b{_PERSON}\b[^.?!]{{0,30}}\b(?:having|had|has)\s+a\s+(?:heart\s+attack|stroke|seizure)\b"
    r"|\bface\s+(?:is\s+)?droop(?:ing|ed)\b|\bslurred\s+speech\b"
    # Bleeding, poisoning, burns, allergy, snake bites.
    r"|\b(?:bleeding\s+(?:heavily|badly|a\s+lot)|(?:heavy|severe|uncontrolled)\s+bleeding|"
    r"won'?t\s+stop\s+bleeding)\b"
    r"|\b(?:overdos(?:e|ed|ing)|been\s+poisoned|(?:drank|swallowed)\s+(?:poison|bleach|"
    r"pesticide|acid|kerosene))\b"
    r"|\banaphyla(?:xis|ctic)\b|\bthroat\s+is\s+(?:closing|swelling)\b"
    rf"|\b(?:snake\s*bite|bitten\s+by\s+a\s+snake|snake\s+bit)\b"
    # Pregnancy.
    r"|\bwater(?:s)?\s+(?:just\s+)?broke\b"
    r"|\bthis\s+is\s+an\s+emergency\b|\b(?:need|send|call)\s+an\s+ambulance\b"
    # Sinhala: chest pain, cannot breathe, unconscious, heavy bleeding.
    r"|පපුවේ\s*(?:වේදනා|කැක්කුම)|හුස්ම\s*ගන්න\s*(?:බෑ|බැහැ|අමාරු)|සිහිය\s*නැ|ලේ\s*ගලනවා",
    re.IGNORECASE,
)


def screen(message: str) -> Alert | None:
    """Return the alert a message should raise, or ``None``."""
    normalized = message.replace("\u2019", "'")
    if _CRISIS.search(normalized):
        return Alert.CRISIS
    if _MEDICAL.search(normalized):
        return Alert.MEDICAL
    return None


def message_for(alert: Alert) -> str:
    return CRISIS_MESSAGE if alert is Alert.CRISIS else EMERGENCY_MESSAGE
