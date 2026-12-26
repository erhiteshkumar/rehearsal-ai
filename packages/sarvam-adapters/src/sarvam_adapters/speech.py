import base64
import binascii
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from time import perf_counter

import httpx

from sarvam_adapters.translate import SarvamError

SPEECH_URL = "https://api.sarvam.ai/text-to-speech"
# A bad key or an empty balance affects every model, so another one cannot help.
ACCOUNT_ERRORS = {401, 402, 403}
MARKUP = re.compile(r"[<>\[\]]")


@dataclass(frozen=True)
class SpeechModel:
    """What one model supports. Models without prefixes ignore the mood."""

    id: str
    max_chars: int
    timeout: float
    mood_prefixes: Mapping[str, str] = field(default_factory=dict)
    temperature: float | None = None  # Higher is more expressive. None keeps the service default.
    speaker: str | None = None  # Replaces the caller's speaker, for a model that needs its own.
    label: str | None = None  # Shown and logged instead of the ID, for a model that must not be named.

    @property
    def name(self) -> str:
        return self.label or self.id


FLASH = SpeechModel(id="bulbul:v4-flash", max_chars=2500, timeout=15)


@dataclass(frozen=True)
class SpeechClip:
    audio: bytes
    model: str
    elapsed_ms: int
    request_id: str | None
    warnings: tuple[str, ...]
    failures: tuple[str, ...]
    """Why each earlier model was skipped, in order. Safe to log and display."""

    @property
    def is_fallback(self) -> bool:
        return bool(self.failures)


def synthesize(
    text: str,
    key: str | None,
    *,
    client: httpx.Client,
    speaker: str,
    language_code: str = "hi-IN",
    mood: str = "Neutral",
    models: Sequence[SpeechModel] = (FLASH,),
) -> SpeechClip:
    """Return a WAV clip from the first model that succeeds.

    Each model is tried once, in order. A model that times out may still be billed.
    """
    if not key or not key.strip():
        raise SarvamError("Set SARVAM_API_KEY in .env.local first.")
    if not text or not text.strip():
        raise SarvamError("Speech text must not be empty.")
    if MARKUP.search(text):
        raise SarvamError("Speech text must not contain markup.")
    if not models:
        raise SarvamError("Choose at least one speech model.")

    failures: list[str] = []
    for model in models:
        prompt = model.mood_prefixes.get(mood, "") + text.strip()
        if len(prompt) > model.max_chars:
            failures.append(f"{model.name}: text exceeds {model.max_chars} characters")
            continue

        start = perf_counter()
        try:
            response = client.post(
                SPEECH_URL,
                headers={"api-subscription-key": key.strip()},
                json={
                    "text": prompt,
                    "language_code": language_code,
                    "model": model.id,
                    "speaker": model.speaker or speaker,
                } | ({} if model.temperature is None else {"temperature": model.temperature}),
                follow_redirects=False,
                timeout=model.timeout,
            )
        except (httpx.RequestError, UnicodeError):
            failures.append(f"{model.name}: request failed or timed out")
            continue
        elapsed_ms = round((perf_counter() - start) * 1000)

        if response.status_code in ACCOUNT_ERRORS:
            raise SarvamError(f"Sarvam returned HTTP {response.status_code}.")
        if not response.is_success:
            failures.append(f"{model.name}: HTTP {response.status_code}")
            continue

        data = _json_object(response)
        audio = _decode_audio(data)
        if audio is None:
            failures.append(f"{model.name}: missing or invalid audio")
            continue

        request_id = data.get("request_id")
        warnings = data.get("warnings")
        return SpeechClip(
            audio=audio,
            model=model.name,
            elapsed_ms=elapsed_ms,
            request_id=request_id if isinstance(request_id, str) else None,
            warnings=tuple(map(str, warnings)) if isinstance(warnings, list) else (),
            failures=tuple(failures),
        )
    raise SarvamError("Speech failed. " + "; ".join(failures) + ".")


def _json_object(response: httpx.Response) -> dict:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _decode_audio(data: dict) -> bytes | None:
    audios = data.get("audios")
    if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
        return None
    try:
        audio = base64.b64decode(audios[0], validate=True)
    except (binascii.Error, ValueError):
        return None
    return audio if audio.startswith(b"RIFF") else None
