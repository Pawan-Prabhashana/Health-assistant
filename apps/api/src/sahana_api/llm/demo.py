"""Offline model for running Sahana without any provider key.

Demo mode keeps the whole application real (sign-in, routing, retrieval, caching,
streaming) and replaces only the language model. Classification uses word lists,
and replies quote the most relevant sentences of the retrieved handbook passages,
so an answer is always text the hospital wrote. It understands far less than a real
model, and the interface says so.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Sequence
from time import perf_counter
from typing import Any

from pydantic import BaseModel

from sahana_api.llm.base import (
    ChatModel,
    Completion,
    LLMResponseError,
    Message,
    Role,
    StreamCompleted,
    StreamEvent,
    StructuredCompletion,
    TextDelta,
    Usage,
)
from sahana_api.text import content_words, language_of, words
from sahana_api.tools.prompts import DEMO_ENGLISH_ONLY
from sahana_api.translations import translate

_WORD_DELAY_SECONDS = 0.018
_MAX_SENTENCES = 3

_SMALL_TALK_TEXT = "hi hello hey hiya ayubowan greetings thanks thank bye goodbye ok okay welcome"
_SMALL_TALK = frozenset(_SMALL_TALK_TEXT.split())
_ABOUT_ME = re.compile(
    r"\b(who are you|what are you|what can you (?:do|help)|how can you help|your name)\b", re.I
)
_CHANGE_REQUEST = re.compile(r"\b(cancel|change|reschedule|move|copy|make|request)\b", re.I)
_OWN_RECORD = re.compile(
    r"\bdo i have (?:an |any )?(?:appointment|booking)"
    r"|\bmy (?:\w+ ){0,2}(?:appointments?|bookings?|records?|status|details|file|mrn)\b"
    r"|\bwhen (?:is|am) (?:my|i)\b|\bpatient (?:id|number) (?:is )?mine\b",
    re.I,
)
_STEPS_ASKED = re.compile(r"\b(how|steps?|procedure|process)\b", re.I)
_LIVE_INFO = re.compile(r"\b(traffic|road closures?|roadblocks?|congestion|train delays?)\b", re.I)

# Words that mark a question as being about a hospital. Everything else is refused,
# as the live guardrail would do for "who is the president?".
_HOSPITAL_WORDS = content_words(
    "hospital clinic ward doctor nurse surgeon specialist consultant patient patients visitor "
    "visit visiting visitors hour hours open opening close closing timing schedule appointment "
    "appointments book booking admission admit admitted discharge discharged register "
    "registration document documents passport identity bill billing payment pay cost insurance "
    "emergency ambulance department departments service services cardiology heart ecg "
    "echocardiogram dermatology skin orthopedics orthopaedics bone fracture physiotherapy "
    "maternity birth baby newborn icu intensive laboratory lab blood test tests result results "
    "sample imaging scan xray ray ultrasound ct mri pharmacy medicine medication cafeteria "
    "food parking car wifi internet network password flower flowers lost property children "
    "child kids guardian referral treatment procedure procedures inspection surgery operation "
    "wound lesion allergy record records location address directions reception desk bed beds "
    "companion partner reach contact phone call wheelchair accessible access lift toilet "
    "deposit refund estimate complaint complaints feedback rights privacy interpreter "
    "paediatrics antenatal delivery injury injured arm leg pain cancer treat"
)

_GREETING = (
    "Hello, I'm Sahana. I can help with visiting hours, departments and clinics, admission and "
    "discharge, and hospital procedures. Once you sign in, I can also show your next "
    "appointment. What would you like to know?"
)
_THANKS = "You're welcome. Is there anything else you'd like to know about the hospital?"


def _last_user_text(messages: Sequence[Message]) -> str:
    return next((item.content for item in reversed(messages) if item.role == "user"), "")


def _is_small_talk(text: str) -> bool:
    tokens = words(text)
    return bool(_ABOUT_ME.search(text)) or (
        len(tokens) <= 5
        and any(token in _SMALL_TALK for token in tokens)
        and not content_words(text) & _HOSPITAL_WORDS
    )


def _previous_question(messages: Sequence[Message]) -> str | None:
    asked = [item.content for item in messages if item.role == "user"]
    return asked[-2] if len(asked) > 1 else None


def _asks_for_own_record(text: str) -> bool:
    return bool(_OWN_RECORD.search(text)) and not _CHANGE_REQUEST.search(text)


def _is_follow_up(text: str) -> bool:
    return bool(re.match(r"\s*(and|what about|how about|also|then)\b", text, re.I))


def _classify_scope(messages: Sequence[Message]) -> dict[str, Any]:
    text = _last_user_text(messages)
    in_scope = (
        _is_small_talk(text)
        or language_of(text) != "en"
        or _asks_for_own_record(text)
        or bool(_CHANGE_REQUEST.search(text) and _OWN_RECORD.search(text))
        or bool(_LIVE_INFO.search(text))
        or bool(content_words(text) & _HOSPITAL_WORDS)
        or (_is_follow_up(text) and _previous_question(messages) is not None)
    )
    return {
        "in_scope": in_scope,
        "category": "hospital" if in_scope else "off_topic",
        "reason": "matched against demo word lists",
    }


def _choose_route(messages: Sequence[Message]) -> dict[str, Any]:
    text = _last_user_text(messages)
    route = "rag"
    if _is_small_talk(text) or language_of(text) != "en":
        route = "direct"
    elif _asks_for_own_record(text):
        route = "crm"
    elif _LIVE_INFO.search(text):
        route = "web_search"
    previous = _previous_question(messages)
    follows = route == "rag" and previous is not None and _is_follow_up(text)
    return {
        "route": route,
        "confidence": 0.9,
        "reason": "matched against demo word lists",
        "needs_patient_identity": route == "crm",
        "standalone_question": f"{text} {previous}"[:500] if follows else None,
    }


def _grade_passages(messages: Sequence[Message]) -> dict[str, Any]:
    prompt = _last_user_text(messages)
    question, _, listing = prompt.partition("\n\nPassages:\n")
    wanted = content_words(question.removeprefix("Question:")) - content_words("hospital")
    passages = re.split(r"(?:^|\n\n)\[(\d+)\] ", listing.rpartition("\n\nGrade each")[0])
    wants_steps = bool(_STEPS_ASKED.search(question))
    overlaps = {}
    for index, passage in zip(passages[1::2], passages[2::2], strict=True):
        heading, _, text = passage.partition(": ")
        title, _, section = heading.rpartition(", ")
        # A word in the section heading says more than one in passing. An introduction
        # has no heading of its own, only the title that every passage shares.
        section = "" if section == title else section
        overlaps[int(index)] = (
            2 * len(wanted & content_words(section))
            + len(wanted & content_words(text))
            + int(wants_steps and "\n2. " in text)
        )
    # Keep only the passages that match as many of the question's words as the best
    # one does, so "ICU visiting" does not also drag in every visiting paragraph.
    best = max(overlaps.values(), default=0)
    return {
        "grades": [
            {"index": index, "relevant": best > 0 and score == best}
            for index, score in overlaps.items()
        ]
    }


_STRUCTURED = {
    "GuardrailVerdict": _classify_scope,
    "RouteDecision": _choose_route,
    "RelevanceGrades": _grade_passages,
}


def _sentences(passage: str) -> list[str]:
    text = " ".join(passage.split())
    return [part for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if part]


def _quote_handbook(question: str, context: str) -> str:
    """Build a reply from whole sentences of the best passage."""
    wanted = content_words(question)
    passages = [block.partition("\n")[2] or block for block in re.split(r"\n\n(?=\[)", context)]
    best = max(passages, key=lambda text: len(wanted & content_words(text)))
    lines = [line.strip() for line in best.splitlines() if line.strip()]
    steps = [line for line in lines if re.match(r"(\d+\.|[-*]) ", line)]
    if len(steps) >= 3:
        # Join wrapped list items back together before quoting them.
        items: list[str] = []
        for line in lines[lines.index(steps[0]) :]:
            if line in steps or not items:
                items.append(line)
            else:
                items[-1] += f" {line}"
        return "Here are the steps from the hospital handbook:\n\n" + "\n".join(items)

    sentences = _sentences(best)
    ranked = sorted(
        range(len(sentences)),
        key=lambda index: (-len(wanted & content_words(sentences[index])), index),
    )
    return " ".join(sentences[index] for index in sorted(ranked[:_MAX_SENTENCES]))


def _reply(messages: Sequence[Message]) -> str:
    prompt = _last_user_text(messages)
    if prompt.startswith("Existing summary:"):
        asked = re.findall(r"^user: (.+)$", prompt, re.M)
        return "The caller asked: " + "; ".join(asked)[:500]
    question, separator, context = prompt.partition("\n\nContext:\n")
    if separator:
        return _quote_handbook(question.removeprefix("Question:\n"), context)
    language = language_of(prompt)
    if language != "en":
        return translate(DEMO_ENGLISH_ONLY, language)
    if any(token in {"thanks", "thank", "bye", "goodbye"} for token in words(prompt)):
        return _THANKS
    return _GREETING


class DemoChatModel(ChatModel):
    """A rule-based stand-in for one model role."""

    def __init__(self, role: Role) -> None:
        self._role = role

    @property
    def model(self) -> str:
        return "demo"

    @staticmethod
    def _usage(started: float) -> Usage:
        return Usage(0, 0, 0, 0.0, round((perf_counter() - started) * 1000, 1))

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> Completion:
        started = perf_counter()
        return Completion(_reply(messages), self.model, "stop", self._usage(started))

    async def complete_structured[T: BaseModel](
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> StructuredCompletion[T]:
        started = perf_counter()
        rule = _STRUCTURED.get(schema.__name__)
        if rule is None:
            raise LLMResponseError(f"demo mode has no rule for {schema.__name__}")
        value = schema.model_validate(rule(messages))
        return StructuredCompletion(
            value, value.model_dump_json(), self.model, self._usage(started)
        )

    async def stream_events(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        started = perf_counter()
        for token in re.findall(r"\S+\s*", _reply(messages)):
            yield TextDelta(token)
            await asyncio.sleep(_WORD_DELAY_SECONDS)
        yield StreamCompleted(self._usage(started))
