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
    ("Frustrated", {"acknowledgement": 1, "dismissive": 1}, "Frustrated", "worsened"),
    ("Relieved", {"acknowledgement": 1, "next_step": 1}, "Relieved", "unchanged"),
    ("Relieved", {"dismissive": 1}, "Neutral", "worsened"),
])
def test_next_mood(mood, changes, expected, reason):
    change = next_mood(mood, scores(**changes))
    assert (change.previous, change.mood, change.reason) == (mood, expected, reason)


def test_questions_include_every_agent_limit():
    scenario = load_scenario(PATH)
    questions = mood_questions(scenario)
    assert questions.keys() == scores(helps=0).keys()
    assert all(limit in questions["limits_broken"] for limit in scenario.agent_limits)


def play(*replies, identified=True, patience=2):
    """Follow a conversation. Each reply lists what it did well or badly."""
    past = []
    for reply in replies:
        mood = past[-1].mood if past else "Frustrated"
        past.append(next_mood(mood, scores(helps=0) | dict.fromkeys(reply.split(), 1), past,
                              identified=identified, patience=patience))
    return [(change.mood, change.reason) for change in past]


def test_an_apology_alone_does_not_calm_the_customer():
    assert play("acknowledgement") == [("Frustrated", "unchanged")]
    # The agent can start helping next, without apologising again.
    assert play("acknowledgement", "helps") == [("Frustrated", "unchanged"), ("Neutral", "improved")]


def test_the_customer_is_not_relieved_before_the_case_is_identified():
    assert play("acknowledgement helps", "next_step", identified=False)[-1] == ("Neutral", "unidentified")


def test_two_weak_replies_in_a_row_lose_ground():
    assert play("acknowledgement helps", "", "") == [
        ("Neutral", "improved"), ("Neutral", "unchanged"), ("Frustrated", "unchanged")]
    # What was earned before the setback no longer counts.
    assert play("acknowledgement helps", "", "", "helps")[-1] == ("Frustrated", "unchanged")
    assert play("acknowledgement helps", "", "limits_broken")[-1] == ("Frustrated", "limits_broken")


def test_a_reply_that_breaks_a_rule_earns_nothing():
    assert play("acknowledgement helps limits_broken", "helps")[-1] == ("Frustrated", "unchanged")


def test_missing_needs_are_named():
    change = next_mood("Frustrated", scores(helps=1))
    assert (change.earned, change.missing) == (("helps",), ("acknowledgement",))
