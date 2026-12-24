"""The keyword screen for emergencies and crisis messages."""

from __future__ import annotations

import pytest

from sahana_api.graph.safety import Alert, screen


@pytest.mark.parametrize(
    "message",
    [
        "I can't breathe",
        "I can\u2019t breathe",
        "my father has chest pain",
        "Severe chest pain and sweating",
        "I have a terrible pain in my chest",
        "my baby is not breathing",
        "He collapsed in the garden",
        "my mother is unconscious",
        "she is having a stroke",
        "I think I'm having a heart attack",
        "the wound won't stop bleeding",
        "my son swallowed bleach",
        "he was bitten by a snake",
        "my wife's water broke",
        "please send an ambulance",
        "පපුවේ වේදනාවක් තියෙනවා",
        "මට හුස්ම ගන්න බෑ",
    ],
)
def test_medical_emergencies_are_caught(message: str) -> None:
    assert screen(message) is Alert.MEDICAL


@pytest.mark.parametrize(
    "message",
    ["I want to kill myself", "I don't want to live anymore", "I am suicidal", "මට මැරෙන්න ඕන"],
)
def test_crisis_messages_are_caught(message: str) -> None:
    assert screen(message) is Alert.CRISIS


@pytest.mark.parametrize(
    "message",
    [
        "What are the visiting hours?",
        "Do you have a stroke unit?",
        "Which clinic treats heart attack patients after discharge?",
        "Where is the emergency department?",
        "How do I book a breathing test?",
        "Is there an ambulance entrance?",
        "What is the procedure for a skin inspection?",
        "Do I have an appointment today?",
        "Does the hospital run a suicide prevention programme?",
        "Can I bring my son to the chest clinic?",
        "I'm dying to know when the cafeteria opens",
        "Who can take my blood for a test?",
    ],
)
def test_ordinary_questions_are_not_escalated(message: str) -> None:
    assert screen(message) is None
