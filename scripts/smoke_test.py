import argparse
import os
import re
import unicodedata
from pathlib import Path
from time import perf_counter

import httpx
from dotenv import load_dotenv
from sarvam_adapters.speech import synthesize
from sarvam_adapters.translate import SarvamError, translate_to_hindi
from sarvam_adapters.turn import acknowledgement_probability, customer_reply, transcribe


def contains_sample_amount(transcript: str) -> bool:
    """Check the two renderings of ₹1,499 observed in this synthetic prompt."""
    text = unicodedata.normalize("NFC", " ".join(transcript.split()))
    return bool(re.search(
        r"(?<![\d,])1,?499(?!\d|[.,]\d)|(?:^| )एक हज(?:़)?ार चार सौ निन्यानवे रुपये(?: |$|[।,.?!])",
        text,
    ))


def check_turn(client: httpx.Client, key: str | None) -> None:
    """Exercise public models using synthetic inputs. No recordings are stored."""
    clip = synthesize(
        "मेरा ₹1,499 का ऑर्डर कल आना था। अब तक क्यों नहीं आया?",
        key, client=client, speaker="ritu_hi_customer",
    )
    print("Bulbul Flash returned audio.")
    transcript = transcribe(clip.audio, key, client=client)
    print("Saaras returned a nonempty transcript.")
    if contains_sample_amount(transcript):
        print("Amount check: matched 1499.")
    else:
        print("WARNING: amount check failed. Review number formatting and audio fidelity.")
    agent = "I am sorry your order is late. Could you share the order ID?"
    probability = acknowledgement_probability(agent, key, client=client)
    print(f"Prism acknowledgement probability: {probability:.3f}")
    reply = customer_reply(agent, key, client=client)
    if not re.search(r"(?<![\w-])RH-2048(?![\w-])", reply):
        raise SarvamError("105B reply did not preserve the order ID.")
    print("105B returned the order ID.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Billable Sarvam checks using synthetic data.")
    parser.add_argument("--turn", action="store_true",
                        help="Check Flash, Saaras, Prism and 105B instead of translation.")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env.local")
    key = os.getenv("SARVAM_API_KEY")
    start = perf_counter()
    try:
        with httpx.Client() as client:
            if args.turn:
                check_turn(client, key)
            else:
                translate_to_hindi("My order is late.", key, client=client)
                print("Sarvam translation succeeded.")
    except SarvamError as error:
        raise SystemExit(str(error)) from None
    print(f"Completed in {(perf_counter() - start) * 1000:.0f} ms.")


if __name__ == "__main__":
    main()
