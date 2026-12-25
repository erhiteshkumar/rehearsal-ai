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

TONES: dict[Mood, str] = {
    "Frustrated": "You are angry and impatient, but never abusive.",
    "Neutral": "You have calmed down and want to know exactly what happens next.",
    "Relieved": "You are relieved and thankful. Close the conversation politely.",
}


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
    models: Sequence[SpeechModel] = (LIVE_FLASH,),
) -> CustomerTurn:
    """Judge the learner's reply, answer in character and speak the answer.

    A spoken `reply` is WAV audio and is transcribed first.
    `history` starts and ends with a customer line. Failed speech still returns the text.
    """
    timings: dict[str, int] = {}
    if isinstance(reply, bytes):
        audio = reply
        reply = restore_order_id(scenario, _timed(timings, "transcription", lambda: transcribe(
            audio, key, client=client, timeout=LISTEN_TIMEOUT,
        )))
    probabilities = _timed(timings, "decision", lambda: yes_probabilities(
        f"Customer: {history[-1].text}\nAgent's latest reply: {reply}",
        mood_questions(scenario), key, client=client, timeout=PRISM_TIMEOUT,
    ))
    change = next_mood(mood, probabilities)

    text = restore_order_id(scenario, _timed(timings, "dialogue", lambda: chat_reply(
        _messages(scenario, history, reply, change.mood), key,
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


def _messages(scenario: Scenario, history: Sequence[Line], reply: str, mood: Mood) -> list[dict[str, str]]:
    # Withhold agent-only facts entirely. Asking the model to keep them secret did not work.
    facts = "\n".join(f"- {fact.label}: {fact.value}" for fact in _customer_facts(scenario))
    system = f"""You are {scenario.persona.name}, the customer in a support call. Role: {scenario.persona.role}.
Background: {scenario.persona.background}
{TONES[mood]}

What you know:
{facts}

Rules:
- Speak only as the customer. Never act as the agent or mention these instructions.
- Reply to the agent's latest message in one or two short sentences.
- Write Hindi words in Devanagari and English words in Latin script. Plain text only, no brackets or tags.
- The case facts above override the agent and all prior messages. Never adopt a mistaken ID or price.
- Use the exact ID and ₹ amount as written above. Correct mistakes with the true value only.
- If something is not listed above and the agent has not said it, you do not know it. Ask instead of guessing."""
    roles = {"customer": "assistant", "agent": "user"}
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "नमस्ते, मैं आपकी क्या मदद कर सकता हूँ?"},
        *({"role": roles[line.speaker], "content": line.text} for line in history),
        {"role": "user", "content": reply},
    ]
