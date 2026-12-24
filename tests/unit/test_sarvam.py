import json

import httpx
import pytest
from sarvam_adapters.translate import (
    DEFAULT_TRANSLATE_MODEL,
    SarvamError,
    translate_text,
    translate_to_hindi,
)


def invoke(handler, key="fake", text="Hello"):
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return translate_to_hindi(text, key, client=client)


@pytest.mark.parametrize("key", [None, " "])
def test_missing_key(key):
    with pytest.raises(SarvamError, match="SARVAM_API_KEY"):
        invoke(lambda request: pytest.fail("unexpected request"), key=key)


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_text(text):
    with pytest.raises(SarvamError, match="must not be empty"):
        invoke(lambda request: pytest.fail("unexpected request"), text=text)


def test_translation():
    def check(request):
        assert request.url == "https://api.sarvam.ai/translate"
        assert request.method == "POST"
        assert request.headers["api-subscription-key"] == "fake"
        assert request.extensions["timeout"]["read"] == 15
        assert json.loads(request.content) == {
            "input": "Hello",
            "source_language_code": "en-IN",
            "target_language_code": "hi-IN",
            "model": DEFAULT_TRANSLATE_MODEL,
        }
        return httpx.Response(200, json={"translated_text": "नमस्ते"})

    assert invoke(check) == "नमस्ते"


def test_translate_text_custom_languages_and_model():
    def check(request):
        assert json.loads(request.content) == {
            "input": "How much?",
            "source_language_code": "en-IN",
            "target_language_code": "kn-IN",
            "model": "sarvam-translate:v1",
        }
        return httpx.Response(200, json={"translated_text": "ಎಷ್ಟು?"})

    with httpx.Client(transport=httpx.MockTransport(check)) as client:
        result = translate_text(
            "How much?",
            "fake",
            client=client,
            source_language_code="en-IN",
            target_language_code="kn-IN",
            model="sarvam-translate:v1",
        )
    assert result == "ಎಷ್ಟು?"


@pytest.mark.parametrize("status", [302, 403, 429, 500])
def test_sanitised_error(status):
    def handler(request):
        assert request.url.host == "api.sarvam.ai"
        return httpx.Response(status, text="private", headers={"location": "https://example.org"})

    with pytest.raises(SarvamError) as exc:
        invoke(handler)
    assert str(exc.value) == f"Sarvam returned HTTP {status}."


def test_timeout():
    def fail(request):
        raise httpx.ReadTimeout("private")

    with pytest.raises(SarvamError) as exc:
        invoke(fail)
    assert str(exc.value) == "Sarvam request failed or timed out."


@pytest.mark.parametrize("body", ["invalid", "[]", "{}", '{"translated_text":" "}'])
def test_invalid_translation(body):
    with pytest.raises(SarvamError, match="Missing translation"):
        invoke(lambda request: httpx.Response(200, text=body))
