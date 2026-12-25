"""Record the two Quick-Test replies with Bulbul Flash. Billable: one request per missing clip."""
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from sarvam_adapters.speech import synthesize
from sarvam_adapters.translate import SarvamError

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "scenarios/customer-support/samples"
SPEAKER = "ritu_hi_customer"

# The scenario's sample replies, with each language in its own script for synthesis.
REPLIES = (
    "Sorry, आपको wait करना पड़ा। क्या आप order ID share कर सकते हैं?",
    "RH-2048 मिल गया। मैं courier से check करके आज 5 बजे तक आपको update दूँगी।",
)


def main() -> None:
    load_dotenv(ROOT / ".env.local")
    FOLDER.mkdir(exist_ok=True)
    try:
        with httpx.Client() as client:
            for number, text in enumerate(REPLIES, 1):
                path = FOLDER / f"delayed-order-{number}.wav"
                if path.exists():
                    print(f"Kept {path.name}.")
                    continue
                clip = synthesize(text, os.getenv("SARVAM_API_KEY"), client=client, speaker=SPEAKER)
                path.write_bytes(clip.audio)
                print(f"Saved {path.name}.")
    except SarvamError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
