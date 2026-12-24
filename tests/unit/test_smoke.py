import runpy
from pathlib import Path

import httpx
import pytest

smoke = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/smoke_test.py"))


@pytest.mark.parametrize("text", ["₹1,999", "₹1,499.50", "₹1,4990", "₹11,499", "₹14990"])
def test_incorrect_amount(text):
    assert not smoke["contains_sample_amount"](text)


@pytest.mark.parametrize("text", [
    "मेरा ₹1499 का order कल आना था, अब तक क्यों नहीं आया?",
    "मेरा एक हज़ार चार सौ निन्यानवे रुपये का order कल आना था, अब तक क्यों नहीं आया?",
])
def test_turn_with_observed_transcripts(text, capsys):
    responses = {
        "/text-to-speech": {"audios": ["UklGRg=="]},
        "/speech-to-text": {"transcript": text},
        "/v2/systemone": {"answers": {"acknowledgement": {"noul": 0.967}}},
        "/v2/chat/completions": {"choices": [
            {"message": {"content": "मेरा ऑर्डर ID RH-2048 है।"}, "finish_reason": "stop"}
        ]},
    }

    def handler(request):
        return httpx.Response(200, json=responses.pop(request.url.path))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        smoke["check_turn"](client, "test")
    assert not responses
    output = capsys.readouterr().out
    assert "Amount check: matched" in output
    assert text not in output
