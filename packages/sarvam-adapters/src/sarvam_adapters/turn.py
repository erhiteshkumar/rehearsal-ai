"""Sarvam calls for a Hindi customer-support turn. No retries or response logging."""

import httpx

from .translate import SarvamError


class NoSpeechError(SarvamError):
    """Saaras answered, but heard no words."""


def _post(
    client: httpx.Client, key: str | None, path: str, *, timeout: float = 30, **payload
) -> dict:
    if not key or not key.strip():
        raise SarvamError("Set SARVAM_API_KEY in .env.local first.")
    try:
        response = client.post(
            "https://api.sarvam.ai" + path,
            headers={"api-subscription-key": key.strip()},
            timeout=timeout,
            follow_redirects=False,
            **payload,
        )
    except (httpx.RequestError, UnicodeError):
        raise SarvamError("Sarvam request failed or timed out.") from None
    if not response.is_success:
        raise SarvamError(f"Sarvam returned HTTP {response.status_code}.")
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise SarvamError("Invalid JSON response from Sarvam.")
    return data


def transcribe(audio: bytes, key: str | None, *, client: httpx.Client, timeout: float = 30,
               language_code: str = "hi-IN") -> str:
    if not audio:
        raise SarvamError("Missing audio.")
    data = _post(
        client, key, "/speech-to-text", timeout=timeout,
        files={"file": ("turn.wav", audio, "audio/wav")},
        data={"model": "saaras:v4", "language_code": language_code, "mode": "codemix"},
    )
    transcript = data.get("transcript")
    if not isinstance(transcript, str):
        raise SarvamError("Missing Saaras transcript.")
    if not transcript.strip():
        raise NoSpeechError("Empty Saaras transcript.")
    return transcript.strip()


def yes_probabilities(
    state: str,
    questions: dict[str, str],
    key: str | None,
    *,
    client: httpx.Client,
    timeout: float = 30,
) -> dict[str, float]:
    """Ask Prism yes/no questions about one state. Return the probability of yes for each."""
    data = _post(client, key, "/v2/systemone", timeout=timeout, json={
        "model": "sarvam-prism",
        "state": state,
        "questions": {
            name: {"type": "noul", "instructions": question} for name, question in questions.items()
        },
    })
    probabilities = {}
    for name in questions:
        try:
            probability = data["answers"][name]["noul"]
        except (KeyError, TypeError):
            probability = None
        if type(probability) not in (int, float) or not 0 <= probability <= 1:
            raise SarvamError("Invalid Prism probability.")
        probabilities[name] = float(probability)
    return probabilities


def chat_reply(
    messages: list[dict[str, str]],
    key: str | None,
    *,
    client: httpx.Client,
    timeout: float = 30,
    model: str = "sarvam-105b",
    max_tokens: int = 512,
) -> str:
    """Return one complete Sarvam 105B message."""
    data = _post(client, key, "/v2/chat/completions", timeout=timeout, json={
        "model": model,
        "messages": messages,
        "reasoning_effort": None,
        "max_tokens": max_tokens,
    })
    try:
        choice = data["choices"][0]
        content = choice["message"]["content"]
        if choice.get("finish_reason") == "length":
            raise SarvamError("Truncated 105B reply.")
    except (KeyError, TypeError, IndexError):
        content = None
    if not isinstance(content, str) or not content.strip():
        raise SarvamError("Missing 105B reply.")
    return content.strip()


def acknowledgement_probability(reply: str, key: str | None, *, client: httpx.Client) -> float:
    question = "Does the support agent acknowledge the customer's delayed order?"
    return yes_probabilities(reply, {"acknowledgement": question}, key, client=client)["acknowledgement"]


def customer_reply(agent: str, key: str | None, *, client: httpx.Client) -> str:
    return chat_reply([
        {"role": "system", "content": (
            "You are a customer whose order is late. Answer the agent in one short Hindi "
            "sentence. If asked, give the exact order ID RH-2048. Do not invent details."
        )},
        {"role": "user", "content": agent},
    ], key, client=client)
