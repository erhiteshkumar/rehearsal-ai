import json

import httpx
import pytest
from sarvam_adapters.translate import SarvamError
from sarvam_adapters.turn import acknowledgement_probability, customer_reply, transcribe


def invoke(fn, response, key="test"):
    def handle(request):
        assert request.url.host == "api.sarvam.ai"
        assert request.headers["api-subscription-key"] == "test"
        if fn is transcribe:
            assert request.url.path == "/speech-to-text"
            assert b"saaras:v4" in request.content and b"turn.wav" in request.content
        elif fn is acknowledgement_probability:
            assert request.url.path == "/v2/systemone"
            assert json.loads(request.content)["model"] == "sarvam-prism"
        else:
            assert request.url.path == "/v2/chat/completions"
            assert json.loads(request.content)["model"] == "sarvam-105b"
        return response

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        return fn(b"sample" if fn is transcribe else "Sorry for the delay.", key, client=client)


@pytest.mark.parametrize("fn,body,expected", [
    (transcribe, {"transcript": " मेरा order "}, "मेरा order"),
    (acknowledgement_probability, {"answers": {"acknowledgement": {"noul": 0}}}, 0),
    (customer_reply, {"choices": [{"message": {"content": "RH-2048"}, "finish_reason": "stop"}]}, "RH-2048"),
])
def test_response(fn, body, expected):
    assert invoke(fn, httpx.Response(200, json=body)) == expected


@pytest.mark.parametrize("fn,body", [
    (transcribe, {"transcript": " "}),
    (acknowledgement_probability, {"answers": {"acknowledgement": {"noul": True}}}),
    (acknowledgement_probability, {"answers": {"acknowledgement": {"noul": 1.1}}}),
    (customer_reply, {"choices": []}),
    (customer_reply, {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]}),
])
def test_rejects_invalid_success(fn, body):
    with pytest.raises(SarvamError):
        invoke(fn, httpx.Response(200, json=body))


def test_no_credentials_or_provider_details_in_errors():
    with pytest.raises(SarvamError, match="SARVAM_API_KEY"):
        invoke(customer_reply, None, key="")
    with pytest.raises(SarvamError) as error:
        invoke(customer_reply, httpx.Response(403, text="private"))
    assert str(error.value) == "Sarvam returned HTTP 403."
