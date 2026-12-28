"""Record the Quick-Test replies with Bulbul Flash, two for each language.

Prints the missing clips. Billable with --run: one request per missing clip.
"""
import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv
from sarvam_adapters.speech import synthesize
from sarvam_adapters.translate import SarvamError

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "scenarios/customer-support/samples"
LANGUAGES = json.loads((ROOT / "scenarios/customer-support/languages/delayed-order.json").read_text())
SPEAKERS = {"en-IN": "simran_en_customer", "ta-IN": "nila_ta_customer",
            "te-IN": "bindu_te_customer", "bn-IN": "roopa_bn_conversational",
            "gu-IN": "pooja_gu_customer", "kn-IN": "spoorthi_kn_customer", "pa-IN": "harpreet_pa_narration",
            "ml-IN": "anagha_ml_companion", "od-IN": "ipsita_or_customer", "mr-IN": "ishita_mr_conversational"}

# The scenario's sample replies, with each language in its own script for synthesis.
HINDI = (
    "Sorry, आपको wait करना पड़ा। क्या आप order ID share कर सकते हैं?",
    "RH-2048 मिल गया। मैं courier से check करके आज 5 बजे तक आपको update दूँगी।",
)


def clips() -> list[tuple[Path, str, str, str]]:
    """The path, language, speaker and text of each clip."""
    hindi = [(FOLDER / f"delayed-order-{number}.wav", "hi-IN", "ritu_hi_customer", text)
             for number, text in enumerate(HINDI, 1)]
    return hindi + [(FOLDER / f"delayed-order-{language}-{number}.wav", language, SPEAKERS[language], text)
                    for language, translation in LANGUAGES.items()
                    for number, text in enumerate(translation["replies"], 1)]


def main() -> None:
    missing = [clip for clip in clips() if not clip[0].exists()]
    for path, _, speaker, text in missing:
        print(f"{path.name}  {speaker}  {text}")
    print(f"{len(missing)} billable requests.")
    if "--run" not in sys.argv or not missing:
        return
    load_dotenv(ROOT / ".env.local")
    FOLDER.mkdir(exist_ok=True)
    try:
        with httpx.Client() as client:
            for path, language, speaker, text in missing:
                clip = synthesize(text, os.getenv("SARVAM_API_KEY"), client=client, speaker=speaker, language_code=language)
                path.write_bytes(clip.audio)
                print(f"Saved {path.name}.")
    except SarvamError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
