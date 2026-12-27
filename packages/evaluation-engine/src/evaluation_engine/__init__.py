"""Rehearsal AI evaluation engine: a coaching report drawn only from the learner's own replies."""

import logging
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import httpx
from contracts.scenario import ORDER_ID, SCRIPTS, Criterion, Playbook, Scenario, fact_tokens, uses_script
from emotion_engine import THRESHOLD
from sarvam_adapters.translate import SarvamError
from sarvam_adapters.turn import chat_reply, yes_probabilities
from voice_engine import CHAT_MODEL, Line
from voice_engine.facts import check_facts, restore_order_id

logger = logging.getLogger(__name__)

# Replies are judged at the same time, so the three stages stay under the proxy's 30-second limit.
PRISM_TIMEOUT = 5
CHAT_TIMEOUT = 12
POINTS = 2  # For each check. Two checks make a criterion worth 4 points.


MAX_STARTERS = 3  # Enough to work on at once.


@dataclass(frozen=True)
class Quote:
    reply: int  # Counted from 1.
    text: str


@dataclass(frozen=True)
class CheckResult:
    id: str
    label: str
    met: bool


@dataclass(frozen=True)
class CriterionResult:
    id: str
    label: str
    points: int
    checks: list[CheckResult]
    quotes: list[Quote]


@dataclass(frozen=True)
class Improvement:
    original: Quote
    text: str
    adds: list[str]  # The checks this version meets that the whole conversation missed.


@dataclass(frozen=True)
class Moment:
    """What one reply did to the character's mood."""

    reply: int
    text: str
    previous: str
    mood: str
    reason: str
    missing: list[str]


@dataclass(frozen=True)
class Report:
    score: int
    points: int
    max_points: int
    criteria: list[CriterionResult]
    improvement: Improvement | None
    drill: str
    not_mentioned: list[str] = field(default_factory=list)  # Job requirements an interview never reached.
    moments: list[Moment] = field(default_factory=list)  # Added by the API, which saw each mood change.


def evaluate(scenario: Scenario, history: Sequence[Line], key: str | None, *, client: httpx.Client) -> Report:
    """Score the learner's replies, then suggest one better reply that passes the same checks.

    `history` alternates, starting and ending with a customer line. A failed suggestion
    still returns the scores.
    """
    play = scenario.playbook
    replies = [index for index, line in enumerate(history) if line.speaker == "agent"]
    if not replies:
        raise ValueError("There are no replies to score.")

    def judge(index: int) -> dict[str, float]:
        return _judge(scenario, history[:index], history[index].text, key, client)

    with ThreadPoolExecutor(max_workers=len(replies)) as pool:
        answers = list(pool.map(judge, replies))
    quotes = [Quote(number, history[index].text) for number, index in enumerate(replies, 1)]
    criteria = [_score(criterion, answers, quotes) for criterion in play.criteria]
    points = sum(criterion.points for criterion in criteria)
    max_points = len(play.checks) * POINTS

    weakest = min(criteria, key=lambda criterion: criterion.points)
    drill = play.flawless_drill if points == max_points else next(
        criterion.drill for criterion in play.criteria if criterion.id == weakest.id
    )
    missed = [check.id for criterion in criteria for check in criterion.checks if not check.met]
    target = _weakest_reply(play, missed, answers)
    try:
        improvement = _improve(scenario, history[:replies[target]], quotes[target], missed, key, client)
    except SarvamError as error:
        logger.warning("Suggestion dropped: %s", error)
        improvement = None
    return Report(round(points * 100 / max_points), points, max_points, criteria, improvement, drill)


def _judge(scenario: Scenario, before: Sequence[Line], reply: str, key: str | None,
           client: httpx.Client) -> dict[str, float]:
    facts = "\n".join(f"- {fact.label}: {fact.value}" for fact in scenario.facts)
    rules = "\n".join(f"- {limit}" for limit in scenario.agent_limits)
    play = scenario.playbook
    answers = yes_probabilities(
        f"Case facts:\n{facts}\n\nThe {play.learner.lower()}'s rules:\n{rules}\n\n"
        f"{play.character}: {before[-1].text}\n{play.learner}'s latest reply: {reply}",
        {check.id: check.question for check in play.checks.values()}, key, client=client, timeout=PRISM_TIMEOUT,
    )
    # IDs and amounts can be compared exactly, so do not leave them to a probability.
    if _changes_facts(scenario, reply):
        answers["wrong_facts"] = 1.0
    # For example, offering to check with the courier is also a specific action, so the two answers must agree.
    for check, proof in play.implied_by.items():
        answers[check] = max(answers[check], answers[proof])
    return answers


def _changes_facts(scenario: Scenario, text: str) -> bool:
    for fact in scenario.facts:
        if fact.id in {"order_id", "order_value"}:
            if fact_tokens(fact.id, text) - fact_tokens(fact.id, fact.value):
                return True
    return False


def _score(criterion: Criterion, answers: Sequence[Mapping[str, float]], quotes: Sequence[Quote]) -> CriterionResult:
    results, cited = [], set()
    for check in criterion.checks:
        yes = [index for index, answer in enumerate(answers) if answer[check.id] >= THRESHOLD]
        results.append(CheckResult(check.id, check.label, not yes if check.mistake else bool(yes)))
        if check.mistake:
            cited.update(yes)
        elif yes:
            cited.add(max(yes, key=lambda index: answers[index][check.id]))
    return CriterionResult(criterion.id, criterion.label, POINTS * sum(result.met for result in results),
                           results, [quotes[index] for index in sorted(cited)])


def _weakest_reply(play: Playbook, missed: Sequence[str], answers: Sequence[Mapping[str, float]]) -> int:
    """The reply to rewrite: the worst mistake, else where the missing step belonged."""
    mistakes = [check for check in missed if play.checks[check].mistake]
    if mistakes:
        return max(range(len(answers)), key=lambda index: max(answers[index][check] for check in mistakes))
    if not play.opening_checks:
        return min(range(len(answers)), key=lambda index: sum(answers[index][check] for check in missed or play.checks))
    return 0 if set(play.opening_checks).intersection(missed) else len(answers) - 1


def _script_rule(reply: str, language: str) -> str:
    """Match how the learner writes. The model tends to copy the script of the customer's lines."""
    if uses_script(language, reply):
        name, script, *_ = SCRIPTS[language]
        return f"Write {name} words in {script} and English words in Latin letters, like the original reply."
    if language not in SCRIPTS:
        return "Write in English, like the original reply."
    if language != "hi-IN":
        return (f"Use only Latin letters, like the original reply. If it is {SCRIPTS[language][0]} typed in Latin letters, "
                "answer the same way. If it is English, answer in English.")
    return ("Use only Latin letters, like the original reply. If it is Hinglish, answer in everyday Hinglish "
            "such as \"aapko update dunga\". If it is English, answer in English.")


def _add_starters(play: Playbook, original: Quote, missed: Sequence[str]) -> Improvement:
    """Keep the learner's own words. An AI rewrite invented experience, which nobody should repeat in an interview."""
    checks = [play.checks[check] for check in missed if play.checks[check].starter][:MAX_STARTERS]
    if not checks:
        raise SarvamError("There is nothing to add to this reply.")
    said = original.text.rstrip()
    said += "" if said[-1] in ".!?" else "."
    return Improvement(original, " ".join([said, *(check.starter for check in checks)]), [check.label for check in checks])


def _improve(scenario: Scenario, before: Sequence[Line], original: Quote, missed: Sequence[str],
             key: str | None, client: httpx.Client) -> Improvement:
    play = scenario.playbook
    if not play.coach:
        return _add_starters(play, original, missed)
    learner = play.learner.lower()
    said = "\n".join(line.text for line in before)
    # The agent does not know the order ID until the customer gives it.
    known = [fact for fact in scenario.facts if fact.id != "order_id" or fact.value in said]
    unknown = ([f"The {learner} does not know the order ID yet, so ask for it. Never write a placeholder such as [Order ID]."]
               if len(known) < len(scenario.facts) else [])
    goals = [play.checks[check].label for check in missed] or ["Keep every strength and make it clearer and warmer"]
    text = chat_reply([
        {"role": "system", "content": "\n".join([
            f"{play.coach} Rewrite the {learner}'s reply so that it is better.",
            f"What the {learner} knows:", *(f"- {fact.label}: {fact.value}" for fact in known), *unknown,
            f"The {learner}'s rules:", *(f"- {limit}" for limit in scenario.agent_limits),
            "Work on these where they fit this moment:", *(f"- {goal}" for goal in goals),
            "Write one to three short sentences.",
            "Do not add facts, promises or contact methods that are not listed above.",
            "Return only the rewritten reply, with no quotation marks or explanation.",
        ])},
        {"role": "user", "content": f"{play.character}: {before[-1].text}\nOriginal reply: {original.text}\n\n{_script_rule(original.text, scenario.language)}"},
    ], key, client=client, timeout=CHAT_TIMEOUT, model=CHAT_MODEL)
    text = restore_order_id(scenario, text.strip("\"“” \n"))

    check_facts(scenario, "", text)
    if any(fact.id == "order_id" for fact in scenario.facts) and set(ORDER_ID.findall(text)) - set(ORDER_ID.findall(said)):
        raise SarvamError("The suggestion uses an ID the customer has not given.")
    if "[" in text:
        raise SarvamError("The suggestion has a blank to fill in.")
    if text == original.text:
        raise SarvamError("The suggestion is unchanged.")
    answers = _judge(scenario, before, text, key, client)
    if any(answers[check.id] >= THRESHOLD for check in play.checks.values() if check.mistake):
        raise SarvamError("The suggestion breaks a rule.")
    adds = [play.checks[check].label for check in missed
            if play.checks[check].mistake or answers[check] >= THRESHOLD]
    if missed and not adds:
        raise SarvamError("The suggestion fixes nothing.")
    return Improvement(original, text, adds)
