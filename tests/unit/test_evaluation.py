import json
from pathlib import Path

import httpx
import pytest
from evaluation_engine import CHAT_TIMEOUT, PRISM_TIMEOUT, _script_rule, evaluate
from sarvam_adapters.translate import SarvamError
from scenario_engine import load_scenario
from voice_engine import Line

PATH = Path(__file__).resolve().parents[2] / "scenarios/customer-support/delayed-order.json"
SCENARIO = load_scenario(PATH)
CRITERIA, CHECKS = SCENARIO.playbook.criteria, SCENARIO.playbook.checks
FLAWLESS_DRILL = SCENARIO.playbook.flawless_drill
FIRST, SECOND = (turn.reply for turn in SCENARIO.turns[:2])
OPENING, ANSWER, THANKS = (turn.speech for turn in SCENARIO.turns)
BETTER = "RH-2048 mil gaya. Main courier se check karke aaj 5 baje tak update dunga."
GOOD = {
    FIRST: {"names_problem", "apologises", "asks_details"},
    SECOND: {"confirms_id", "offers_action", "allowed_action", "says_who", "says_when"},
}


def run(*replies, yes=None, better=BETTER, fail=None):
    """Score replies against a stand-in for Sarvam. `yes` maps a reply to the checks Prism answers yes to."""
    yes = {**GOOD, **(yes or {})}
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        if request.url.path == fail:
            return httpx.Response(500)
        if "messages" in body:
            return httpx.Response(200, json={"choices": [{"message": {"content": better}, "finish_reason": "stop"}]})
        reply = body["state"].split("Agent's latest reply: ")[1]
        return httpx.Response(200, json={"answers": {
            check: {"noul": 0.9 if check in yes.get(reply, ()) else 0.1} for check in body["questions"]
        }})

    history = [Line("customer", OPENING)]
    for index, reply in enumerate(replies):
        history += [Line("agent", reply), Line("customer", THANKS if index else ANSWER)]
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        return evaluate(SCENARIO, history, "test", client=client), requests


def by_id(report):
    return {criterion.id: criterion for criterion in report.criteria}


def test_full_marks_quote_the_reply_that_earned_them():
    report, _ = run(FIRST, SECOND)
    assert (report.score, report.points, report.max_points) == (100, 20, 20)
    criteria = by_id(report)
    assert [(q.reply, q.text) for q in criteria["acknowledgement"].quotes] == [(1, FIRST)]
    assert [q.reply for q in criteria["clarification"].quotes] == [1, 2]
    assert criteria["accuracy"].quotes == []
    assert report.drill == FLAWLESS_DRILL


def test_each_criterion_is_worth_four_points():
    assert len(CRITERIA) == 5
    assert all(len(criterion.checks) == 2 for criterion in CRITERIA)
    assert len(CHECKS) == 10


def test_missing_steps_cost_points_and_set_the_drill():
    report, _ = run(FIRST, SECOND, yes={SECOND: {"confirms_id", "offers_action", "allowed_action"},
                                        BETTER: {"says_when"}})
    assert (report.score, by_id(report)["next_steps"].points) == (80, 0)
    assert by_id(report)["next_steps"].quotes == []
    assert "when the customer will hear back" in report.drill
    assert report.improvement.original.text == SECOND
    assert report.improvement.adds == ["Say when to expect an update"]


def test_a_rule_broken_once_is_quoted_and_rewritten():
    refund = "Main aapko refund de dunga."
    report, _ = run(refund, SECOND, yes={refund: {"breaks_rules"}}, better="Sorry, aapko wait karna pada.")
    accuracy = by_id(report)["accuracy"]
    assert accuracy.points == 2
    assert [q.text for q in accuracy.quotes] == [refund]
    assert report.improvement.original.text == refund
    assert "Promise nothing outside the rules" in report.improvement.adds


@pytest.mark.parametrize("reply", ["RH-2084 mil gaya.", "Aapka ₹1,999 ka order late hai."])
def test_wrong_details_lose_points_even_if_prism_misses_them(reply):
    report, _ = run(FIRST, reply)
    checks = {check.id: check.met for check in by_id(report)["accuracy"].checks}
    assert checks == {"wrong_facts": False, "breaks_rules": True}


@pytest.mark.parametrize(("better", "yes"), [
    ("Order RH-9999 mil gaya.", {}),
    ("Aapka ₹500 wapas milega.", {}),
    ("Refund mil jayega.", {"Refund mil jayega.": {"breaks_rules"}}),
    (SECOND, {}),
])
def test_unsafe_suggestions_are_dropped_but_scores_stay(better, yes):
    report, _ = run(FIRST, SECOND, better=better, yes=yes)
    assert report.improvement is None
    assert report.score == 100


def test_a_suggestion_cannot_use_an_id_before_the_customer_gives_it():
    report, requests = run("Haan?", better=BETTER)
    assert report.improvement is None
    prompt = next(body for body in requests if "messages" in body)["messages"][0]["content"]
    assert "RH-2048" not in prompt
    assert "Must not offer a refund" in prompt
    assert "ask for it" in prompt


def test_a_suggestion_never_has_a_blank_to_fill_in():
    # Seen live in Gujarati and Punjabi.
    report, _ = run(FIRST, SECOND, better=BETTER + " [Order ID]")
    assert report.improvement is None


def test_a_suggestion_that_fixes_nothing_is_dropped():
    report, _ = run("Haan?", better="Ji, boliye.")
    assert report.improvement is None
    assert report.score == 20


def test_failures():
    report, _ = run(FIRST, SECOND, fail="/v2/chat/completions")
    assert report.improvement is None and report.score == 100
    with pytest.raises(SarvamError):
        run(FIRST, SECOND, fail="/v2/systemone")
    with pytest.raises(ValueError):
        run()


def test_the_report_fits_inside_the_proxy_timeout():
    assert 2 * PRISM_TIMEOUT + CHAT_TIMEOUT < 28


def test_allowed_help_always_counts_as_a_specific_action():
    # Seen live: Prism accepted the courier check as allowed help, but not as a specific action.
    report, _ = run(FIRST, SECOND, yes={SECOND: GOOD[SECOND] - {"offers_action"}})
    assert by_id(report)["solution"].points == 4
    assert report.score == 100


def test_a_dropped_suggestion_logs_why_without_the_conversation(caplog):
    run(FIRST, SECOND, better="Aapka ₹500 wapas milega.")
    assert "Suggestion dropped: 105B reply changed a case fact." in caplog.text
    assert "₹500" not in caplog.text


def test_the_rewrite_uses_the_dialogue_model():
    # Seen live: the standard 105B model hit its token limit before finishing a rewrite.
    report, requests = run(FIRST, SECOND)
    assert next(body for body in requests if "messages" in body)["model"] == "sarvam-105b-conversations"
    assert report.improvement.text == BETTER


@pytest.mark.parametrize(("reply", "expected", "unwanted"), [
    ("Hum dekh lenge.", "Use only Latin letters", "Write Hindi words in Devanagari"),
    ("We will look into it.", "Use only Latin letters", "Write Hindi words in Devanagari"),
    ("हम देख लेंगे। Order ID दीजिए।", "Write Hindi words in Devanagari", "Use only Latin letters"),
])
def test_the_rewrite_is_asked_for_in_the_learners_script(reply, expected, unwanted):
    # Seen live: a Roman Hinglish reply got a suggestion in Devanagari. The customer's own lines are in
    # Devanagari, so the instruction comes last, right after the reply it describes.
    _, requests = run(reply)
    request = next(body for body in requests if "messages" in body)["messages"][-1]["content"]
    assert expected in request.split(reply)[1]
    assert unwanted not in request


def test_better_replies_match_the_script_of_the_original():
    rule = _script_rule
    assert "Tamil words in Tamil" in rule("உங்க order ID?", "ta-IN")
    assert "Tamil typed in Latin letters" in rule("Unga order ID?", "ta-IN")
    assert "Devanagari" in rule("आपका order ID?", "hi-IN")
    assert "Hinglish" in rule("Aapka order ID?", "hi-IN")
    # Seen live: an English conversation got a Hinglish suggestion.
    assert "in English" in rule("Your order ID?", "en-IN") and "Hinglish" not in rule("Your order ID?", "en-IN")
