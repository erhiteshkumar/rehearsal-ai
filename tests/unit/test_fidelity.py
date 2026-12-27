import json
from pathlib import Path

import pytest
from evaluation_engine.fidelity import Detail, compare, edits

AMOUNT = Detail("₹1,499", ("1499 रुपये", "1499", "एक हज़ार चार सौ निन्यानवे रुपये"))
ORDER = Detail("RH-2048", ("RH2048",))
CASES = json.loads((Path(__file__).resolve().parents[2] / "benchmarks/datasets/voicelab.json").read_text())


def test_edits():
    assert edits("kitten", "sitting") == 3
    assert edits([], ["a"]) == edits(["a"], []) == 1
    assert edits("same", "same") == 0


@pytest.mark.parametrize("heard", [
    "मेरा ₹1,499 का order", "मेरा 1499 रुपये का order.", "मेरा एक हजार चार सौ निन्यानवे रुपये का Order!",
])
def test_equal_ways_to_say_an_amount_are_not_errors(heard):
    result = compare("मेरा ₹1,499 का order।", heard, [AMOUNT])
    assert (result.kept, result.changed, result.word_edits) == (["₹1,499"], [], 0)


@pytest.mark.parametrize("heard", ["मेरा ₹1,999 का order", "मेरा 14990 का order", "मेरा का order"])
def test_changed_amounts_are_caught(heard):
    assert compare("मेरा ₹1,499 का order", heard, [AMOUNT]).changed == ["₹1,499"]


def test_ids_and_error_counts():
    assert compare("ID RH-2048 है", "ID RH2048 है", [ORDER]).word_edits == 0
    result = compare("ID RH-2048 है", "ID RH-2084 था", [ORDER])
    assert result.changed == ["RH-2048"]
    assert result.words == 3 and result.word_edits >= 2


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_every_line_matches_itself_and_its_accepted_forms(case):
    details = [Detail(d["value"], tuple(d["accept"])) for d in case["details"]]
    assert compare(case["text"], case["text"], details).word_edits == 0
    for detail in details:
        assert detail.value in case["text"]
        for form in detail.accept:
            result = compare(case["text"], case["text"].replace(detail.value, form), details)
            assert (result.changed, result.word_edits) == ([], 0), form


def test_lines_are_safe_to_send():
    assert len({case["id"] for case in CASES}) == len(CASES) == 16
    assert all(len(case["text"]) <= 500 and not set("<>[]") & set(case["text"]) for case in CASES)


def test_english_short_forms_are_not_changes():
    assert compare("I've paid, and it hasn't come!", "I have paid and it has not come.").word_edits == 0
