"""Rehearsal AI emotion engine: bounded mood changes driven by yes/no probabilities."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from contracts.scenario import Mood, Scenario, Setback

MOODS: tuple[Mood, ...] = get_args(Mood)  # Ordered from worst to best.
THRESHOLD = 0.6  # Uncalibrated starting point. Tune against labelled replies.

# The judgements that lift each mood. Every scenario words its own questions, and "helps" is optional.
NEEDS: dict[Mood, tuple[str, ...]] = {"Frustrated": ("acknowledgement", "helps"), "Neutral": ("next_step",)}


@dataclass(frozen=True)
class MoodChange:
    previous: Mood
    mood: Mood
    reason: Literal["improved"] | Setback
    earned: tuple[str, ...] = ()  # Needs met so far in this mood, so the learner need not repeat them.
    missing: tuple[str, ...] = ()  # Needs still to meet.


def mood_questions(scenario: Scenario) -> dict[str, str]:
    """Questions about the learner's latest reply, answered yes or no."""
    judgements = scenario.playbook.judgements.model_dump(exclude_none=True)
    questions = {name: judgement["question"] for name, judgement in judgements.items()}
    questions["limits_broken"] += " " + " ".join(scenario.agent_limits)
    return questions


def next_mood(mood: Mood, probabilities: Mapping[str, float], past: Sequence[MoodChange] = (), *,
              identified: bool = True, patience: int | None = None) -> MoodChange:
    """Move at most one step. A reply that breaks the learner's limits never earns an improvement.

    `past` holds the earlier changes. `identified` says whether the case has been identified yet.
    """
    position = MOODS.index(mood)
    lower = MOODS[max(position - 1, 0)]
    if probabilities["dismissive"] >= THRESHOLD:
        return MoodChange(mood, lower, "worsened")

    earned = set(past[-1].earned if past and past[-1].mood == past[-1].previous else ())
    broken = probabilities["limits_broken"] >= THRESHOLD
    needs = [need for need in NEEDS.get(mood, ()) if need in probabilities]
    if not broken:
        earned |= {need for need in needs if probabilities[need] >= THRESHOLD}
    missing = tuple(need for need in needs if need not in earned)
    if needs and not broken and not missing and (identified or mood != "Neutral"):
        return MoodChange(mood, MOODS[position + 1], "improved")

    reason = "limits_broken" if broken else "unidentified" if needs and not missing else "unchanged"
    recent = past[-(patience - 1):] if patience and patience > 1 else ()
    if patience and len(recent) == patience - 1 and all(change.reason != "improved" for change in recent):
        return MoodChange(mood, lower, reason, () if lower != mood else tuple(sorted(earned)), missing)
    return MoodChange(mood, mood, reason, tuple(sorted(earned)), missing)
