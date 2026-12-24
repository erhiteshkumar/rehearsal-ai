import httpx

DEFAULT_TRANSLATE_MODEL = "mayura:v1"


class SarvamError(Exception):
    """A provider failure safe to print in the CLI."""


def translate_text(
    text: str,
    key: str | None,
    *,
    client: httpx.Client,
    source_language_code: str = "en-IN",
    target_language_code: str = "hi-IN",
    model: str = DEFAULT_TRANSLATE_MODEL,
) -> str:
    if not key or not key.strip():
        raise SarvamError("Set SARVAM_API_KEY in .env.local first.")
    if not text or not text.strip():
        raise SarvamError("Translation text must not be empty.")
    try:
        response = client.post(
            "https://api.sarvam.ai/translate",
            headers={"api-subscription-key": key.strip()},
            json={
                "input": text,
                "source_language_code": source_language_code,
                "target_language_code": target_language_code,
                "model": model,
            },
            follow_redirects=False,
            timeout=15,
        )
    except (httpx.RequestError, UnicodeError):
        raise SarvamError("Sarvam request failed or timed out.") from None
    if not response.is_success:
        raise SarvamError(f"Sarvam returned HTTP {response.status_code}.")
    try:
        data = response.json()
    except ValueError:
        data = None
    result = data.get("translated_text") if isinstance(data, dict) else None
    if not isinstance(result, str) or not result.strip():
        raise SarvamError("Missing translation in Sarvam response.")
    return result


def translate_to_hindi(
    text: str,
    key: str | None,
    *,
    client: httpx.Client,
    model: str = DEFAULT_TRANSLATE_MODEL,
) -> str:
    return translate_text(
        text,
        key,
        client=client,
        source_language_code="en-IN",
        target_language_code="hi-IN",
        model=model,
    )
