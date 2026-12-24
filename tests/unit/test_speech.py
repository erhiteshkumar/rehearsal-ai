import base64
import json

import httpx
import pytest
from sarvam_adapters.speech import FLASH, SpeechModel, synthesize
from sarvam_adapters.translate import SarvamError

WAV = b"RIFF" + bytes(40)
EXPRESSIVE = SpeechModel(id="expressive", max_chars=20, timeout=60, mood_prefixes={"Frustrated": "(cross) "})
BOTH = (EXPRESSIVE, FLASH)


def ok(audio=WAV, **fields):
    return httpx.Response(200, json={"audios": [base64.b64encode(audio).decode()], **fields})


def run(handler, text="Hello", key="fake", **options):
    """Synthesise against a fake API and return the clip with the model IDs requested."""
    requested = []

    def record(request):
        body = json.loads(request.content)
        requested.append(body["model"])
        return handler(request, body)

    with httpx.Client(transport=httpx.MockTransport(record)) as client:
        clip = synthesize(text, key, client=client, speaker="voice", **options)
    return clip, requested


def unexpected(request, body):
    pytest.fail("unexpected request")


def test_flash_request_and_clip():
    def check(request, body):
        assert request.url == "https://api.sarvam.ai/text-to-speech"
        assert request.method == "POST"
        assert request.headers["api-subscription-key"] == "fake"
        assert request.extensions["timeout"]["read"] == FLASH.timeout
        assert body == {
            "text": "Hello",
            "language_code": "hi-IN",
            "model": "bulbul:v4-flash",
            "speaker": "voice",
        }
        return ok(request_id="r1", warnings=["changed"])

    clip, _ = run(check, text=" Hello ", mood="Frustrated")
    assert (clip.audio, clip.model, clip.request_id) == (WAV, "bulbul:v4-flash", "r1")
    assert clip.warnings == ("changed",)
    assert clip.elapsed_ms >= 0
    assert not clip.is_fallback


@pytest.mark.parametrize(("mood", "sent"), [("Frustrated", "(cross) Hello"), ("Neutral", "Hello")])
def test_mood_prefix_uses_first_model(mood, sent):
    def check(request, body):
        assert body["text"] == sent
        assert request.extensions["timeout"]["read"] == 60
        return ok(warnings=None)

    clip, requested = run(check, mood=mood, models=BOTH)
    assert requested == ["expressive"]
    assert clip.warnings == ()


@pytest.mark.parametrize("status", [302, 400, 422, 429, 500, 503])
def test_falls_back_without_the_first_models_prefix(status):
    def handler(request, body):
        if body["model"] == "expressive":
            return httpx.Response(status, text="private")
        assert body["text"] == "Hello"
        return ok()

    clip, requested = run(handler, mood="Frustrated", models=BOTH)
    assert requested == ["expressive", "bulbul:v4-flash"]
    assert clip.model == "bulbul:v4-flash"
    assert clip.is_fallback
    assert clip.failures == (f"expressive: HTTP {status}",)


def test_falls_back_after_timeout():
    def handler(request, body):
        if body["model"] == "expressive":
            raise httpx.ReadTimeout("private")
        return ok()

    clip, _ = run(handler, models=BOTH)
    assert clip.failures == ("expressive: request failed or timed out",)


def test_prefix_counts_towards_limit_and_skips_the_request():
    clip, requested = run(lambda request, body: ok(), text="a" * 15, mood="Frustrated", models=BOTH)
    assert requested == ["bulbul:v4-flash"]
    assert clip.failures == ("expressive: text exceeds 20 characters",)


@pytest.mark.parametrize("status", [401, 402, 403])
def test_account_errors_do_not_try_another_model(status):
    requested = []

    def handler(request):
        requested.append(request)
        return httpx.Response(status, text="private")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with client, pytest.raises(SarvamError) as exc:
        synthesize("Hello", "fake", client=client, speaker="voice", models=BOTH)
    assert str(exc.value) == f"Sarvam returned HTTP {status}."
    assert len(requested) == 1


@pytest.mark.parametrize(
    "body",
    [
        "invalid",
        "[]",
        "{}",
        '{"audios":[]}',
        '{"audios":[null]}',
        '{"audios":["not base64!"]}',
        '{"audios":["bm90IGF1ZGlv"]}',
    ],
)
def test_invalid_audio(body):
    with pytest.raises(SarvamError, match="missing or invalid audio"):
        run(lambda request, _: httpx.Response(200, text=body))


def test_reports_every_failure_without_private_details():
    with pytest.raises(SarvamError) as exc:
        run(lambda request, body: httpx.Response(500, text="private"), models=BOTH)
    assert str(exc.value) == "Speech failed. expressive: HTTP 500; bulbul:v4-flash: HTTP 500."


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"key": None}, "SARVAM_API_KEY"),
        ({"key": " "}, "SARVAM_API_KEY"),
        ({"text": " "}, "must not be empty"),
        ({"text": "<b>Hello"}, "markup"),
        ({"text": "Hello [note]"}, "markup"),
        ({"models": ()}, "at least one"),
    ],
)
def test_rejects_bad_input_before_any_request(options, message):
    with pytest.raises(SarvamError, match=message):
        run(unexpected, **options)
