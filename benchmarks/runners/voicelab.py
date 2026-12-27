"""Record the same lines with two voices, check them with Saaras and write a report that is safe to publish.

Without --run this only prints the plan. With --run it makes billable requests. The unreleased model is
read from VOICELAB_BETA_MODEL, its mood controls from VOICELAB_BETA_MOODS (JSON), and it is only ever called "Beta" in output. Raw results stay in ignored folders.
"""
import argparse
import io
import json
import os
import statistics
import wave
from array import array
from dataclasses import replace
from datetime import date
from pathlib import Path

import httpx
from dotenv import load_dotenv
from evaluation_engine.fidelity import Detail, compare
from sarvam_adapters.speech import FLASH, SpeechModel, synthesize
from sarvam_adapters.translate import SarvamError
from sarvam_adapters.turn import transcribe

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "benchmarks/datasets/voicelab.json"
MORE_CASES = ROOT / "benchmarks/datasets/voicelab-languages.json"  # One mood round for each other language.
RAW = ROOT / "benchmarks/results/voicelab"
PUBLIC = ROOT / "benchmarks/cache/voicelab"
LANGUAGE = "hi-IN"
ROUNDS = ("plain", "mood")  # Default settings, then each voice at its most expressive.
MOST_EXPRESSIVE = 1.0  # The highest documented Flash temperature.
LOUDNESS = 3000  # Target RMS of 16-bit samples, so a louder voice has no advantage.
PEAK = 32000
MAX_FAILURES_IN_A_ROW = 3


def record(cases, voices, speaker, key, client, raw=RAW):
    """Fill in missing results. Finished ones are kept, so running again never pays for them twice."""
    raw.mkdir(parents=True, exist_ok=True)
    path = raw / "attempts.json"
    attempts = json.loads(path.read_text()) if path.exists() else []
    failures = 0
    for case in cases:
        for label, model in voices[case["round"]].items():
            mine = [a for a in attempts if (a["case"], a["voice"]) == (case["id"], label)]
            saved = next((a for a in mine if a["ok"]), None)
            if saved and saved.get("transcript"):
                continue
            clip_path = raw / f"{case['id']}-{label.lower()}.wav"
            attempt = saved
            language = case.get("language", LANGUAGE)
            try:
                if not attempt:
                    attempt = {"case": case["id"], "voice": label, "ok": False, "made": date.today().isoformat()}
                    attempts.append(attempt)
                    clip = synthesize(case["text"], key, client=client, speaker=speaker,
                                      language_code=language, mood=case["intent"], models=(model,))
                    clip_path.write_bytes(clip.audio)
                    attempt |= {"ok": True, "elapsed_ms": clip.elapsed_ms, "request_id": clip.request_id}
                attempt["transcript"] = transcribe(clip_path.read_bytes(), key, client=client, language_code=language)
                failures = 0
                print(f"{case['id']} · {label}: done")
            except SarvamError as error:
                failures += 1
                attempt["error"] = str(error).replace(model.id, label)
                print(f"{case['id']} · {label}: {attempt['error']}")
            finally:
                path.write_text(json.dumps(attempts, ensure_ascii=False, indent=1))
            if failures == MAX_FAILURES_IN_A_ROW:
                raise SystemExit("Stopped after three failures in a row. Run again to continue.")
    return attempts


def plan(cases, attempts):
    """Count the requests still needed: speech, Saaras, and characters to speak."""
    saved = {(a["case"], a["voice"]): bool(a.get("transcript")) for a in attempts if a["ok"]}
    wanted = [(case, (case["id"], label)) for case in cases for label in ("Flash", "Beta")]
    speech = [case for case, key in wanted if key not in saved]
    return len(speech), sum(not saved.get(key) for _, key in wanted), sum(len(case["text"]) for case in speech)


def summarise(cases, attempts, language=LANGUAGE):
    """Score each round of one language separately, because the settings differ. Skip rounds without results."""
    cases = [case for case in cases if case.get("language", LANGUAGE) == language]
    rounds = [_score(name, [case for case in cases if case["round"] == name], attempts) for name in ROUNDS]
    return {"language": language, "rounds": [found for found in rounds if found["voices"]]}


def _score(name, cases, attempts):
    ids = {case["id"] for case in cases}
    attempts = [a for a in attempts if a["case"] in ids]
    labels = ("Flash", "Beta")
    report = {"id": name, "made": max((a["made"] for a in attempts), default=""), "voices": [], "cases": []}
    totals = {label: [] for label in labels}
    for case in cases:
        details = [Detail(d["value"], tuple(d["accept"])) for d in case["details"]]
        results = {}
        for label in labels:
            good = next((a for a in attempts if (a["case"], a["voice"]) == (case["id"], label)
                         and a["ok"] and a.get("transcript")), None)
            if good:
                found = compare(case["text"], good["transcript"], details)
                totals[label].append((found, good["elapsed_ms"]))
                results[label] = {"transcript": good["transcript"], "changed": found.changed}
        report["cases"].append({"id": case["id"], "intent": case["intent"], "text": case["text"],
                                "details": [d.value for d in details], "results": results})
    for label in labels:
        found = [item for item, _ in totals[label]]
        times = [ms for _, ms in totals[label]]
        if not found:
            continue
        report["voices"].append({
            "label": label,
            "attempts": sum(a["voice"] == label for a in attempts),
            "clips": len(found),
            "details_kept": sum(len(f.kept) for f in found),
            "details": sum(len(f.kept) + len(f.changed) for f in found),
            "word_error": round(sum(f.word_edits for f in found) / sum(f.words for f in found), 4),
            "character_error": round(sum(f.character_edits for f in found) / sum(f.characters for f in found), 4),
            "median_ms": round(statistics.median(times)),
            "slowest_ms": max(times),
        })
    return report


def level(audio: bytes) -> bytes:
    """Match loudness and rebuild the file, which also removes any metadata."""
    with wave.open(io.BytesIO(audio)) as clip:
        if clip.getsampwidth() != 2 or clip.getnchannels() != 1:
            raise SystemExit("Expected 16-bit mono audio.")
        rate, samples = clip.getframerate(), array("h", clip.readframes(clip.getnframes()))
    if not samples or not any(samples):
        raise SystemExit("A clip is silent.")
    rms = (sum(s * s for s in samples) / len(samples)) ** 0.5
    gain = min(LOUDNESS / rms, PEAK / max(max(samples), -min(samples)))
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        clip.writeframes(array("h", (round(s * gain) for s in samples)).tobytes())
    return out.getvalue()


def publish(report, secrets, raw=RAW, public=PUBLIC):
    """Write only labelled results. Refuse if a private name slipped in."""
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if any(secret and secret.casefold() in text.casefold() for secret in secrets):
        raise SystemExit("Not published: the report contains a private name.")
    clips = public / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    for case in (case for found in report["rounds"] for case in found["cases"]):
        for label in case["results"]:
            name = f"{case['id']}-{label.lower()}.wav"
            (clips / name).write_bytes(level((raw / name).read_bytes()))
    name = "report.json" if report["language"] == LANGUAGE else f"report-{report['language']}.json"
    (public / name).write_text(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", action="store_true", help="Make the missing billable requests.")
    parser.add_argument("--rescore", action="store_true", help="Score saved results again, without any requests.")
    parser.add_argument("--only", nargs="+", metavar="ID", help="Record only these lines.")
    parser.add_argument("--languages", nargs="+", metavar="CODE", help="Use only these languages, such as ta-IN.")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env.local")
    beta, speaker = os.getenv("VOICELAB_BETA_MODEL"), os.getenv("VOICELAB_SPEAKER")
    moods = json.loads(os.getenv("VOICELAB_BETA_MOODS") or "{}")
    if not beta or not speaker or not moods:
        raise SystemExit("Set VOICELAB_BETA_MODEL, VOICELAB_BETA_MOODS and VOICELAB_SPEAKER privately first.")
    model = SpeechModel(id=beta, max_chars=500, timeout=90)
    voices = {"plain": {"Flash": FLASH, "Beta": model},
              "mood": {"Flash": replace(FLASH, temperature=MOST_EXPRESSIVE), "Beta": replace(model, mood_prefixes=moods)}}
    cases = [*json.loads(CASES.read_text()), *json.loads(MORE_CASES.read_text())]
    languages = list(dict.fromkeys(case.get("language", LANGUAGE) for case in cases))
    if unknown := set(args.languages or ()) - set(languages):
        raise SystemExit(f"No lines for {', '.join(sorted(unknown))}. Choose from {', '.join(languages)}.")
    languages = args.languages or languages
    chosen = [case for case in cases if case.get("language", LANGUAGE) in languages
              and (not args.only or case["id"] in args.only)]
    path = RAW / "attempts.json"
    attempts = json.loads(path.read_text()) if path.exists() else []
    if args.run:
        with httpx.Client() as client:
            attempts = record(chosen, voices, speaker, os.getenv("SARVAM_API_KEY"), client)
    elif not args.rescore:
        speech, checks, letters = plan(chosen, attempts)
        print(f"At most {speech} speech requests ({letters} characters) and {checks} Saaras requests. Add --run to start.")
        return
    for language in languages:
        report = summarise(cases, attempts, language)
        if report["rounds"]:
            publish(report, (beta, speaker, *moods.values()))
            print(language, json.dumps({found["id"]: found["voices"] for found in report["rounds"]}, indent=1))


if __name__ == "__main__":
    main()
