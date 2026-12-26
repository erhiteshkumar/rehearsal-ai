"""Rehearsal AI voice engine: one learner reply in, one customer turn out."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Literal

import httpx
from contracts.scenario import Fact, Mood, Scenario
from emotion_engine import MoodChange, mood_questions, next_mood
from sarvam_adapters.speech import FLASH, SpeechClip, SpeechModel, synthesize
from sarvam_adapters.translate import SarvamError
from sarvam_adapters.turn import chat_reply, transcribe, yes_probabilities

from .facts import check_facts, restore_order_id

# Together these stay under the web proxy's 30-second limit.
LISTEN_TIMEOUT = 7
PRISM_TIMEOUT = 4
CHAT_TIMEOUT = 9
CHAT_MODEL = "sarvam-105b-conversations"  # The 105B variant tuned for real-time dialogue.
LIVE_FLASH = replace(FLASH, timeout=8)


@dataclass(frozen=True)
class Line:
    speaker: Literal["customer", "agent"]
    text: str


@dataclass(frozen=True)
class CustomerTurn:
    reply: str  # What the learner said, transcribed if spoken.
    text: str
    change: MoodChange
    probabilities: dict[str, float]
    clip: SpeechClip | None
    speech_error: str | None
    timings_ms: dict[str, int]


def run_turn(
    scenario: Scenario,
    history: Sequence[Line],
    reply: str | bytes,
    mood: Mood,
    key: str | None,
    *,
    client: httpx.Client,
    speaker: str,
    last: bool = False,
    models: Sequence[SpeechModel] = (LIVE_FLASH,),
) -> CustomerTurn:
    """Judge the learner's reply, answer in character and speak the answer.

    A spoken `reply` is WAV audio and is transcribed first.
    `last` marks the learner's final reply, so the character can close.
    `history` starts and ends with a customer line. Failed speech still returns the text.
    """
    timings: dict[str, int] = {}
    if isinstance(reply, bytes):
        audio = reply
        reply = restore_order_id(scenario, _timed(timings, "transcription", lambda: transcribe(
            audio, key, client=client, timeout=LISTEN_TIMEOUT, language_code=scenario.language,
        )))
    # Some judgements compare the reply with the facts, such as a resume.
    known = ("Facts:\n" + "\n".join(f"- {fact.label}: {fact.value}" for fact in scenario.facts) + "\n\n"
             if scenario.playbook.judge_sees_facts else "")
    probabilities = _timed(timings, "decision", lambda: yes_probabilities(
        f"{known}{scenario.playbook.character}: {history[-1].text}\n{scenario.playbook.learner}'s latest reply: {reply}",
        mood_questions(scenario), key, client=client, timeout=PRISM_TIMEOUT,
    ))
    change = next_mood(mood, probabilities)

    text = restore_order_id(scenario, _timed(timings, "dialogue", lambda: chat_reply(
        _messages(scenario, history, reply, change.mood, last), key,
        client=client, timeout=CHAT_TIMEOUT, model=CHAT_MODEL,
    )))
    check_facts(scenario, reply, text)

    clip = speech_error = None
    try:
        clip = _timed(timings, "speech", lambda: synthesize(
            text, key, client=client, speaker=speaker,
            language_code=scenario.language, mood=change.mood, models=models,
        ))
    except SarvamError as error:
        speech_error = str(error)
    return CustomerTurn(reply, text, change, probabilities, clip, speech_error, timings)


def _timed[T](timings: dict[str, int], stage: str, call: Callable[[], T]) -> T:
    start = perf_counter()
    try:
        return call()
    finally:
        timings[stage] = round((perf_counter() - start) * 1000)


def _customer_facts(scenario: Scenario) -> list[Fact]:
    return [fact for fact in scenario.facts if not fact.agent_only]


def _messages(scenario: Scenario, history: Sequence[Line], reply: str, mood: Mood,
              last: bool) -> list[dict[str, str]]:
    # Withhold agent-only facts entirely. Asking the model to keep them secret did not work.
    facts = "\n".join(f"- {fact.label}: {fact.value}" for fact in _customer_facts(scenario))
    play = scenario.playbook
    rules = "\n".join(f"- {rule}" for rule in
                      (*play.dialogue_rules, *([play.closing] if last and play.closing else [])))
    system = f"""You are {scenario.persona.name}, {play.setting}. Role: {scenario.persona.role}.
Background: {scenario.persona.background}
{play.moods[mood].tone}

What you know:
{facts}

Rules:
{rules}"""
    roles = {"customer": "assistant", "agent": "user"}
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": play.greeting},
        *({"role": roles[line.speaker], "content": line.text} for line in history),
        {"role": "user", "content": reply},
    ]
