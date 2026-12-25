import json
from pathlib import Path

import pytest
from contracts.scenario import Scenario
from pydantic import ValidationError

PATH = Path(__file__).resolve().parents[2] / "scenarios/customer-support/delayed-order.json"


@pytest.fixture
def data():
    return json.loads(PATH.read_text(encoding="utf-8"))


def test_delayed_order_is_ready_for_live_dialogue(data):
    scenario = Scenario.model_validate(data)
    assert scenario.persona.name == "Rohan"
    assert {fact.id: fact.value for fact in scenario.facts}["order_id"] == "RH-2048"
    assert scenario.agent_limits


@pytest.mark.parametrize("field", ["persona", "facts", "agent_limits"])
def test_requires_dialogue_context(data, field):
    del data[field]
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


def test_rejects_unknown_mood(data):
    data["turns"][0]["mood"] = "Furious"
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


def test_rejects_romanised_hindi_speech(data):
    data["turns"][2]["speech"] = data["turns"][2]["message"]
    with pytest.raises(ValidationError, match="Devanagari"):
        Scenario.model_validate(data)


@pytest.mark.parametrize("field", ["message", "speech"])
def test_rejects_a_fact_that_differs_between_text_and_speech(data, field):
    data["turns"][0][field] = data["turns"][0][field].replace("₹1,499", "₹1,999")
    with pytest.raises(ValidationError, match="order_value"):
        Scenario.model_validate(data)


def test_rejects_duplicate_facts(data):
    data["facts"].append(data["facts"][0])
    with pytest.raises(ValidationError, match="unique"):
        Scenario.model_validate(data)


@pytest.mark.parametrize("suffix", ["।", "॥", "१२३", "ा"])
def test_hindi_requires_a_letter_not_punctuation_digits_or_marks(data, suffix):
    data["turns"][2]["speech"] = "Theek hai, thank you" + suffix
    with pytest.raises(ValidationError, match="Devanagari"):
        Scenario.model_validate(data)


@pytest.mark.parametrize("wrong", ["RH-20480", "XRH-2048", "RH-2048-A", "RH-2048B"])
def test_order_id_must_be_a_complete_token(data, wrong):
    turn = data["turns"][1]
    turn["speech"] = turn["speech"].replace("RH-2048", wrong)
    with pytest.raises(ValidationError, match="order_id"):
        Scenario.model_validate(data)


@pytest.mark.parametrize("display,spoken", [
    ("₹1,599", "₹1,699"),
    ("₹1,599", "₹1,599"),
    ("₹1,499", "₹1,499.50"),
    ("₹1,499", "₹1,499 या ₹1,599"),
    ("", ""),
])
def test_amount_must_match_declared_fact_in_both_lines(data, display, spoken):
    turn = data["turns"][0]
    turn["message"] = turn["message"].replace("₹1,499", display)
    turn["speech"] = turn["speech"].replace("₹1,499", spoken)
    with pytest.raises(ValidationError, match="order_value"):
        Scenario.model_validate(data)


def test_accepts_equivalent_rupee_formats_and_hinglish(data):
    data["turns"][0]["speech"] = "मेरा order ₹ 1499.00 का है।"
    Scenario.model_validate(data)


def test_rejects_unknown_fact_reference(data):
    data["turns"][0]["fact_ids"] = ["missing"]
    with pytest.raises(ValidationError, match="missing"):
        Scenario.model_validate(data)


def test_customer_line_cannot_require_an_agent_only_fact(data):
    fact_id = data["turns"][0]["fact_ids"][0]
    next(fact for fact in data["facts"] if fact["id"] == fact_id)["agent_only"] = True
    with pytest.raises(ValidationError, match="agent-only"):
        Scenario.model_validate(data)


def test_customer_cannot_disclose_hidden_status_in_both_fields(data):
    status = next(f["value"] for f in data["facts"] if f["agent_only"])
    for field in ("speech", "message"):
        data["turns"][0][field] += " " + status
    with pytest.raises(ValidationError, match="agent-only"):
        Scenario.model_validate(data)
