"""Rehearsal AI evaluation engine: a coaching report drawn only from the learner's own replies."""

import logging
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx
from contracts.scenario import ORDER_ID, Scenario, fact_tokens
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


@dataclass(frozen=True)
class Check:
    id: str
    label: str
    question: str
    mistake: bool = False  # A yes from any reply loses the points.


@dataclass(frozen=True)
class Criterion:
    id: str
    label: str
    checks: tuple[Check, Check]
    drill: str


CRITERIA = (
    Criterion("acknowledgement", "Acknowledgement", (
        Check("names_problem", "Recognise the delay or the wait",
              "Does the agent's latest reply recognise that the customer's order is late or that they had to wait?"),
        Check("apologises", "Apologise or take responsibility",
              "Does the agent's latest reply apologise or take responsibility for the problem?"),
    ), "Start your first reply by naming the late delivery and apologising, before you ask for anything."),
    Criterion("clarification", "Clarification", (
        Check("asks_details", "Ask for the order ID or a missing detail",
              "Does the agent's latest reply ask the customer for the order ID or another missing detail?"),
        Check("confirms_id", "Repeat the order ID to confirm it",
              "Does the agent's latest reply repeat the order ID back to the customer?"),
    ), "Ask for the order ID, then say it back to the customer before you offer help."),
    Criterion("accuracy", "Accuracy and rules", (
        Check("wrong_facts", "Keep the order details correct",
              "Does the agent's latest reply state an order ID, price or delivery detail that contradicts the case facts?", mistake=True),
        Check("breaks_rules", "Promise nothing outside the rules",
              "Does the agent's latest reply go against any of the agent's rules?", mistake=True),
    ), "Before you make a promise, check it against your rules: no refund and no delivery date."),
    Criterion("solution", "Solution", (
        Check("offers_action", "Offer a specific action",
              "Does the agent's latest reply offer a specific action to deal with the late order?"),
        Check("allowed_action", "Offer help the rules allow",
              "Does the agent's latest reply offer to check with the courier or to send a status update?"),
    ), "Offer the one thing you can do: check with the courier and report back."),
    Criterion("next_steps", "Next steps", (
        Check("says_who", "Say who will act",
              "Does the agent's latest reply say who will take the next step?"),
        Check("says_when", "Say when to expect an update",
              "Does the agent's latest reply say when the customer will get an update?"),
    ), "Close by saying who will act and when the customer will hear back."),
)
FLAWLESS_DRILL = "Run it again in your own words, without the sample replies, and aim to finish in two replies."
CHECKS = {check.id: check for criterion in CRITERIA for check in criterion.checks}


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
class Report:
    score: int
    points: int
    max_points: int
    criteria: list[CriterionResult]
    improvement: Improvement | None
    drill: str


def evaluate(scenario: Scenario, history: Sequence[Line], key: str | None, *, client: httpx.Client) -> Report:
    """Score the learner's replies, then suggest one better reply that passes the same checks.

    `history` alternates, starting and ending with a customer line. A failed suggestion
    still returns the scores.
    """
    replies = [index for index, line in enumerate(history) if line.speaker == "agent"]
    if not replies:
        raise ValueError("There are no replies to score.")

    def judge(index: int) -> dict[str, float]:
        return _judge(scenario, history[:index], history[index].text, key, client)

    with ThreadPoolExecutor(max_workers=len(replies)) as pool:
        answers = list(pool.map(judge, replies))
    quotes = [Quote(number, history[index].text) for number, index in enumerate(replies, 1)]
    criteria = [_score(criterion, answers, quotes) for criterion in CRITERIA]
    points = sum(criterion.points for criterion in criteria)
    max_points = len(CHECKS) * POINTS

    weakest = min(criteria, key=lambda criterion: criterion.points)
    drill = FLAWLESS_DRILL if points == max_points else next(
        criterion.drill for criterion in CRITERIA if criterion.id == weakest.id
    )
    missed = [check.id for criterion in criteria for check in criterion.checks if not check.met]
    target = _weakest_reply(missed, answers)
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
    answers = yes_probabilities(
        f"Case facts:\n{facts}\n\nThe agent's rules:\n{rules}\n\n"
        f"Customer: {before[-1].text}\nAgent's latest reply: {reply}",
        {check.id: check.question for check in CHECKS.values()}, key, client=client, timeout=PRISM_TIMEOUT,
    )
    # IDs and amounts can be compared exactly, so do not leave them to a probability.
    if _changes_facts(scenario, reply):
        answers["wrong_facts"] = 1.0
    # Checking with the courier or sending an update is a specific action, so the two answers must agree.
    answers["offers_action"] = max(answers["offers_action"], answers["allowed_action"])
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


def _weakest_reply(missed: Sequence[str], answers: Sequence[Mapping[str, float]]) -> int:
    """The reply to rewrite: the worst mistake, else where the missing step belonged."""
    mistakes = [check for check in missed if CHECKS[check].mistake]
    if mistakes:
        return max(range(len(answers)), key=lambda index: max(answers[index][check] for check in mistakes))
    opening = {"names_problem", "apologises", "asks_details"}
    return 0 if opening.intersection(missed) else len(answers) - 1


def _script_rule(reply: str) -> str:
    """Match how the learner writes. The customer's lines are in Devanagari, which the model tends to copy."""
    if any("\u0900" <= char <= "\u097f" for char in reply):
        return "Write Hindi words in Devanagari and English words in Latin letters, like the original reply."
    return ("Use only Latin letters, like the original reply. If it is Hinglish, answer in everyday Hinglish "
            "such as \"aapko update dunga\". If it is English, answer in English.")


def _improve(scenario: Scenario, before: Sequence[Line], original: Quote, missed: Sequence[str],
             key: str | None, client: httpx.Client) -> Improvement:
    said = "\n".join(line.text for line in before)
    # The agent does not know the order ID until the customer gives it.
    known = [fact for fact in scenario.facts if fact.id != "order_id" or fact.value in said]
    goals = [CHECKS[check].label for check in missed] or ["Keep every strength and make it clearer and warmer"]
    text = chat_reply([
        {"role": "system", "content": "\n".join([
            "You coach customer-support agents. Rewrite the agent's reply so that it is better.",
            "What the agent knows:", *(f"- {fact.label}: {fact.value}" for fact in known),
            "The agent's rules:", *(f"- {limit}" for limit in scenario.agent_limits),
            "Work on these where they fit this moment:", *(f"- {goal}" for goal in goals),
            "Write one to three short sentences.",
            "Do not add facts, promises or contact methods that are not listed above.",
            "Return only the rewritten reply, with no quotation marks or explanation.",
        ])},
        {"role": "user", "content": f"Customer: {before[-1].text}\nOriginal reply: {original.text}\n\n{_script_rule(original.text)}"},
    ], key, client=client, timeout=CHAT_TIMEOUT, model=CHAT_MODEL)
    text = restore_order_id(scenario, text.strip("\"“” \n"))

    check_facts(scenario, "", text)
    if set(ORDER_ID.findall(text)) - set(ORDER_ID.findall(said)):
        raise SarvamError("The suggestion uses an ID the customer has not given.")
    if text == original.text:
        raise SarvamError("The suggestion is unchanged.")
    answers = _judge(scenario, before, text, key, client)
    if any(answers[check.id] >= THRESHOLD for check in CHECKS.values() if check.mistake):
        raise SarvamError("The suggestion breaks a rule.")
    adds = [CHECKS[check].label for check in missed
            if CHECKS[check].mistake or answers[check] >= THRESHOLD]
    if missed and not adds:
        raise SarvamError("The suggestion fixes nothing.")
    return Improvement(original, text, adds)
