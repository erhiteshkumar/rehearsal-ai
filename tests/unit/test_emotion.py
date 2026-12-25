from pathlib import Path

import pytest
from emotion_engine import THRESHOLD, mood_questions, next_mood
from scenario_engine import load_scenario

PATH = Path(__file__).resolve().parents[2] / "scenarios/customer-support/delayed-order.json"


def scores(**changes):
    return {"acknowledgement": 0, "next_step": 0, "dismissive": 0, "limits_broken": 0, **changes}


@pytest.mark.parametrize(("mood", "changes", "expected", "reason"), [
    ("Frustrated", {"acknowledgement": THRESHOLD}, "Neutral", "improved"),
    ("Frustrated", {"acknowledgement": THRESHOLD - 0.01}, "Frustrated", "unchanged"),
    ("Frustrated", {"next_step": 1}, "Frustrated", "unchanged"),
    ("Frustrated", {"acknowledgement": 1, "next_step": 1}, "Neutral", "improved"),
    ("Neutral", {"next_step": 1}, "Relieved", "improved"),
    ("Neutral", {"acknowledgement": 1}, "Neutral", "unchanged"),
    ("Neutral", {"next_step": 1, "limits_broken": 1}, "Neutral", "limits_broken"),
    ("Neutral", {"next_step": 1, "dismissive": 1}, "Frustrated", "worsened"),
    ("Frustrated", {"acknowledgement": 1, "dismissive": 1}, "Frustrated", "unchanged"),
    ("Relieved", {"acknowledgement": 1, "next_step": 1}, "Relieved", "unchanged"),
    ("Relieved", {"dismissive": 1}, "Neutral", "worsened"),
])
def test_next_mood(mood, changes, expected, reason):
    change = next_mood(mood, scores(**changes))
    assert (change.previous, change.mood, change.reason) == (mood, expected, reason)


def test_questions_include_every_agent_limit():
    scenario = load_scenario(PATH)
    questions = mood_questions(scenario)
    assert questions.keys() == scores().keys()
    assert all(limit in questions["limits_broken"] for limit in scenario.agent_limits)
