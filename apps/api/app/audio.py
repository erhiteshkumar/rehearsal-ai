"""Check a recording before it can use any credits."""
import io
import wave
from array import array

from fastapi import HTTPException, Request

MAX_SECONDS = 30  # The Saaras limit for one request.
MIN_SECONDS = 0.3
MAX_BYTES = 3 * 1024 * 1024  # 30 seconds at 48 kHz, plus headers.
SILENCE = 200  # Peak 16-bit sample level. Quiet speech is well above this.


async def recorded_wav(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "audio/wav":
        raise HTTPException(415, "Send the recording as audio/wav.")
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_BYTES:
            raise HTTPException(413, "Recording too large.")
    check_wav(bytes(audio))
    return bytes(audio)


def check_wav(audio: bytes) -> None:
    try:
        with wave.open(io.BytesIO(audio)) as clip:
            rate = clip.getframerate()
            valid = clip.getnchannels() == 1 and clip.getsampwidth() == 2 and 8000 <= rate <= 48000
            frames = clip.readframes(clip.getnframes()) if valid else b""
    except (wave.Error, EOFError):
        valid = False
    if not valid:
        raise HTTPException(422, "The recording must be 16-bit mono WAV.")

    # Measure the audio itself, because a header can claim any length.
    seconds = len(frames) / 2 / rate
    if seconds > MAX_SECONDS:
        raise HTTPException(422, f"Keep the recording under {MAX_SECONDS} seconds.")
    if seconds < MIN_SECONDS:
        raise HTTPException(422, "The recording is too short.")
    samples = array("h", frames[: len(frames) // 2 * 2])
    if max(max(samples), -min(samples)) < SILENCE:
        raise HTTPException(422, "No sound was recorded. Check your microphone.")
