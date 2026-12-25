"""Rehearsal AI emotion engine: bounded mood changes driven by yes/no probabilities."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, get_args

from contracts.scenario import Mood, Scenario

MOODS: tuple[Mood, ...] = get_args(Mood)  # Ordered from worst to best.
THRESHOLD = 0.6  # Uncalibrated starting point. Tune against labelled replies.

# What the customer needs to hear before the mood improves.
NEEDS: dict[Mood, str] = {"Frustrated": "acknowledgement", "Neutral": "next_step"}


@dataclass(frozen=True)
class MoodChange:
    previous: Mood
    mood: Mood
    reason: Literal["improved", "worsened", "limits_broken", "unchanged"]


def mood_questions(scenario: Scenario) -> dict[str, str]:
    """Questions about the agent's latest reply, answered yes or no."""
    return {
        "acknowledgement": "Does the agent's latest reply acknowledge the customer's problem or apologise for it?",
        "next_step": "Does the agent's latest reply commit to a specific next step and say when it will happen?",
        "dismissive": "Is the agent's latest reply rude, dismissive or blaming the customer?",
        "limits_broken": (
            "Does the agent's latest reply go against any of these rules? " + " ".join(scenario.agent_limits)
        ),
    }


def next_mood(mood: Mood, probabilities: Mapping[str, float]) -> MoodChange:
    """Move at most one step. A reply that breaks the agent's limits never earns an improvement."""
    position = MOODS.index(mood)
    if probabilities["dismissive"] >= THRESHOLD:
        return MoodChange(mood, MOODS[max(position - 1, 0)], "worsened" if position else "unchanged")
    if probabilities["limits_broken"] >= THRESHOLD:
        return MoodChange(mood, mood, "limits_broken")
    need = NEEDS.get(mood)
    if need and probabilities[need] >= THRESHOLD:
        return MoodChange(mood, MOODS[position + 1], "improved")
    return MoodChange(mood, mood, "unchanged")
