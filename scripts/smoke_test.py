import os
from pathlib import Path
from time import perf_counter

import httpx
from dotenv import load_dotenv
from sarvam_adapters.translate import SarvamError, translate_to_hindi


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env.local")
    start = perf_counter()
    try:
        with httpx.Client() as client:
            translate_to_hindi("My order is late.", os.getenv("SARVAM_API_KEY"), client=client)
    except SarvamError as error:
        raise SystemExit(str(error)) from None
    print(f"Sarvam translation succeeded in {(perf_counter() - start) * 1000:.0f} ms.")


if __name__ == "__main__":
    main()
