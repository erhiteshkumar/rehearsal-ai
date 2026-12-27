"""VoiceLab end to end with a fake Sarvam: record, publish, listen and vote."""
import base64
import importlib.util
import io
import json
import wave
from array import array
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from evaluation_engine.fidelity import Detail, compare
from sarvam_adapters.speech import FLASH, SpeechModel
from test_turns import Browser, sarvam  # noqa: F401  (isolates the database)

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("voicelab_runner", ROOT / "benchmarks/runners/voicelab.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)

SECRET, SPEAKER, TAG = "secret-model-9", "secret-speaker", "(secret-tag)"
BETA = SpeechModel(id=SECRET, max_chars=500, timeout=90)
VOICES = {"plain": {"Flash": FLASH, "Beta": BETA},
          "mood": {"Flash": replace(FLASH, temperature=1.0),
                   "Beta": replace(BETA, mood_prefixes={"Frustrated": TAG, "Relieved": TAG})}}
ALL = json.loads(runner.CASES.read_text())
CASES = ALL[:4]
MOOD = next(case for case in ALL if case["round"] == "mood")


def tone(level):
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", ""))
        clip.writeframes(array("h", [level, -level] * 800).tobytes())
    return out.getvalue()


class Fake:
    """Beta is louder and mishears nothing. Flash changes every order ID."""

    def __init__(self):
        self.calls, self.fail, self.last, self.spoken = [], None, None, []

    def __call__(self, request):
        path = request.url.path
        self.calls.append(path)
        if path == self.fail:
            return httpx.Response(500)
        if path == "/text-to-speech":
            self.last = json.loads(request.content)
            self.spoken.append(self.last)
            loud = 20000 if self.last["model"] == SECRET else 1000
            return httpx.Response(200, json={"audios": [base64.b64encode(tone(loud)).decode()], "request_id": "r1"})
        text = self.last["text"].removeprefix(TAG)
        return httpx.Response(200, json={
            "transcript": text if self.last["model"] == SECRET else text.replace("RH-2048", "RH-9999")})


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICELAB_DIR", str(tmp_path / "public"))
    return tmp_path


def record(lab, fake, cases=CASES):
    with httpx.Client(transport=httpx.MockTransport(fake)) as client:
        return runner.record(cases, VOICES, SPEAKER, "test", client, lab / "raw")


def make(lab, fake=None, cases=CASES):
    report = runner.summarise(cases, record(lab, fake or Fake(), cases))
    runner.publish(report, (SECRET, SPEAKER, TAG), lab / "raw", lab / "public")
    return report


@pytest.fixture
def visitor(lab):
    make(lab)
    browser = Browser()
    browser.get_lab = lambda: browser.request("GET", "/api/voicelab").json()
    browser.vote = lambda pair, choice: browser.request("POST", "/api/voicelab/votes", json={"pair": pair, "choice": choice})
    return browser


def test_results_compare_both_voices(lab):
    flash, beta = make(lab)["rounds"][0]["voices"]
    assert (flash["label"], beta["label"]) == ("Flash", "Beta")
    assert (flash["details_kept"], flash["details"]) == (3, 6)
    assert (beta["details_kept"], beta["word_error"]) == (6, 0)
    assert flash["word_error"] > 0


def test_running_again_costs_nothing_and_failures_are_counted(lab):
    fake = Fake()
    fake.fail = "/text-to-speech"
    with pytest.raises(SystemExit):
        record(lab, fake)
    assert len(fake.calls) == 3
    fake.fail = None
    report = runner.summarise(CASES, record(lab, fake))["rounds"][0]
    assert sum(voice["attempts"] for voice in report["voices"]) == 11
    assert sum(voice["clips"] for voice in report["voices"]) == 8
    fake.calls.clear()
    record(lab, fake)
    assert fake.calls == []


def test_a_failed_transcript_does_not_pay_for_the_clip_twice(lab):
    fake = Fake()
    fake.fail = "/speech-to-text"
    with pytest.raises(SystemExit):
        record(lab, fake)
    made = fake.calls.count("/text-to-speech")
    fake.fail = None
    record(lab, fake)
    assert fake.calls.count("/text-to-speech") == 8 and made == 3


def test_private_names_never_leave_the_raw_folder(lab, visitor):
    page = visitor.request("GET", "/api/voicelab")
    pair = page.json()["pairs"][0]["id"]
    clip = visitor.request("GET", f"/api/voicelab/clips/{pair}/a")
    vote = visitor.vote(pair, "a")
    for response in (page, clip, vote):
        assert response.status_code == 200
        seen = response.text + str(response.headers)
        assert SECRET not in seen and SPEAKER not in seen
    for path in (lab / "public").rglob("*"):
        assert SECRET not in path.name
        assert path.is_dir() or SECRET.encode() not in path.read_bytes()


def test_publishing_stops_if_a_private_name_slips_in(lab):
    report = make(lab)
    report["rounds"][0]["cases"][0]["results"]["Beta"]["transcript"] = f"made by {SECRET.upper()}"
    (lab / "public/report.json").unlink()
    with pytest.raises(SystemExit, match="private name"):
        runner.publish(report, (SECRET, SPEAKER), lab / "raw", lab / "public")
    assert not (lab / "public/report.json").exists()


def test_unexpected_report_fields_are_not_served(lab, visitor):
    path = lab / "public/report.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"model": SECRET}))
    response = visitor.request("GET", "/api/voicelab")
    assert response.status_code == 500
    assert SECRET not in response.text


def ballot(response, pair):
    assert response.status_code == 200
    return next(item["vote"] for item in response.json()["pairs"] if item["id"] == pair)


def test_one_vote_per_pair(visitor):
    lab = visitor.get_lab()
    assert len(lab["pairs"]) == 4
    assert all(pair["vote"] is None for pair in lab["pairs"])
    pair = lab["pairs"][0]["id"]
    first = ballot(visitor.vote(pair, "a"), pair)
    assert {first["a"], first["b"]} == {"Flash", "Beta"}
    assert first["choice"] == "a"
    assert ballot(visitor.vote(pair, "b"), pair) == first
    votes = visitor.get_lab()["rounds"][0]["votes"]
    assert votes == {"Flash": 0, "Beta": 0, "Tie": 0, first["a"]: 1}
    second = lab["pairs"][1]["id"]
    assert ballot(visitor.vote(second, "tie"), second)["choice"] == "tie"


def test_clips_match_the_reveal_and_have_equal_loudness(lab, visitor):
    pair = visitor.get_lab()["pairs"][0]["id"]
    clips = {side: visitor.request("GET", f"/api/voicelab/clips/{pair}/{side}").content for side in "ab"}
    reveal = ballot(visitor.vote(pair, "tie"), pair)
    for side in "ab":
        assert clips[side] == (lab / f"public/clips/{pair}-{reveal[side].lower()}.wav").read_bytes()
    levels = [max(array("h", clip[44:])) for clip in clips.values()]
    assert levels == [runner.LOUDNESS] * 2


def test_order_differs_between_browsers(visitor):
    pair = visitor.get_lab()["pairs"][0]["id"]
    orders = set()
    for _ in range(24):
        browser = Browser()
        browser.request("GET", "/api/voicelab")
        response = browser.request("POST", "/api/voicelab/votes", json={"pair": pair, "choice": "tie"})
        orders.add(ballot(response, pair)["a"])
    assert orders == {"Flash", "Beta"}


def test_names_and_totals_stay_hidden_until_the_mood_round_is_done(lab):
    moods = [case for case in ALL if case["round"] == "mood"]
    make(lab, cases=[CASES[0], *moods])
    browser = Browser()
    browser.request("GET", "/api/voicelab")

    def vote(pair, choice):
        return browser.request("POST", "/api/voicelab/votes", json={"pair": pair, "choice": choice})

    for left, pair in zip(range(6, 0, -1), [CASES[0], *moods[:-1]]):
        page = vote(pair["id"], "a")
        assert ballot(page, pair["id"]) == {"choice": "a", "a": None, "b": None}
        assert page.json()["votes_until_reveal"] == left
        assert all(found["votes"] is None for found in page.json()["rounds"])
        assert page.json() == browser.request("GET", "/api/voicelab").json()
    done = vote(moods[-1]["id"], "b").json()
    assert done["votes_until_reveal"] == 0
    assert all({pair["vote"]["a"], pair["vote"]["b"]} == {"Flash", "Beta"} for pair in done["pairs"])
    assert [sum(found["votes"].values()) for found in done["rounds"]] == [1, 6]


def test_bad_requests(visitor):
    pair = visitor.get_lab()["pairs"][0]["id"]
    assert Browser().request("GET", f"/api/voicelab/clips/{pair}/a").status_code == 400
    assert visitor.request("GET", f"/api/voicelab/clips/{pair}/c").status_code == 422
    assert visitor.request("GET", "/api/voicelab/clips/nope/a").status_code == 404
    assert visitor.vote("nope", "a").status_code == 404


def test_empty_before_any_recording(lab):
    data = Browser().request("GET", "/api/voicelab").json()
    assert data == {"language": "hi-IN", "languages": [], "votes_until_reveal": 0, "rounds": [], "pairs": []}


def test_mood_round_uses_each_voices_own_controls(lab):
    fake = Fake()
    record(lab, fake, [CASES[0], MOOD])
    plain, tagged = fake.spoken[:2], fake.spoken[2:]
    assert all("temperature" not in sent and TAG not in sent["text"] for sent in plain)
    assert (tagged[0]["temperature"], tagged[0]["text"]) == (1.0, MOOD["text"])
    assert (tagged[1]["text"], "temperature" in tagged[1]) == (TAG + MOOD["text"], False)


def test_plan_counts_only_missing_requests(lab):
    attempts = record(lab, Fake())
    assert runner.plan(CASES, []) == (8, 8, 2 * sum(len(case["text"]) for case in CASES))
    assert runner.plan([*CASES, MOOD], attempts) == (2, 2, 2 * len(MOOD["text"]))


def test_rounds_keep_separate_votes_and_only_mood_allows_neither(lab):
    make(lab, cases=[CASES[0], MOOD])
    browser = Browser()
    pairs = browser.request("GET", "/api/voicelab").json()["pairs"]
    assert [pair["round"] for pair in pairs] == ["mood", "plain"]

    def vote(pair, choice):
        return browser.request("POST", "/api/voicelab/votes", json={"pair": pair, "choice": choice})

    assert vote(CASES[0]["id"], "neither").status_code == 422
    vote(CASES[0]["id"], "tie")
    assert ballot(vote(MOOD["id"], "neither"), MOOD["id"])["choice"] == "neither"
    votes = [found["votes"] for found in browser.request("GET", "/api/voicelab").json()["rounds"]]
    assert votes == [{"Flash": 0, "Beta": 0, "Tie": 1}, {"Flash": 0, "Beta": 0, "Tie": 0, "Neither": 1}]
    page = browser.request("GET", "/api/voicelab").text
    assert TAG not in page and SECRET not in page


MORE = json.loads(runner.MORE_CASES.read_text())
TAMIL = [case for case in MORE if case["language"] == "ta-IN"]


def test_each_language_is_recorded_and_checked_in_that_language(lab):
    fake, heard = Fake(), []

    def watch(request):
        if request.url.path == "/speech-to-text":
            heard.append(b"ta-IN" in request.content)
        return fake(request)

    record(lab, watch, TAMIL[:1])
    assert [sent["language_code"] for sent in fake.spoken] == ["ta-IN"] * 2
    assert heard == [True, True]


def test_languages_keep_their_own_votes_and_reveal(lab):
    cases = [MOOD, *TAMIL]
    attempts = record(lab, Fake(), cases)
    for language in ("hi-IN", "ta-IN"):
        runner.publish(runner.summarise(cases, attempts, language), (SECRET, SPEAKER, TAG), lab / "raw", lab / "public")
    browser = Browser()

    def view(language):
        return browser.request("GET", f"/api/voicelab?language={language}").json()

    def vote(pair):
        return browser.request("POST", "/api/voicelab/votes", json={"pair": pair, "choice": "a"}).json()

    assert view("hi-IN")["languages"] == ["hi-IN", "ta-IN"]
    assert [pair["id"] for pair in view("ta-IN")["pairs"]] == [case["id"] for case in TAMIL]
    assert view("fr-FR") == view("hi-IN") == browser.request("GET", "/api/voicelab").json()

    assert vote(MOOD["id"])["votes_until_reveal"] == 0
    assert view("ta-IN")["votes_until_reveal"] == 4 and view("ta-IN")["rounds"][0]["votes"] is None
    for case in TAMIL:
        page = vote(case["id"])
        assert page["language"] == "ta-IN"
    assert sum(page["rounds"][0]["votes"].values()) == 4
    assert sum(view("hi-IN")["rounds"][0]["votes"].values()) == 1


def test_new_lines_have_unique_ids_and_find_their_own_details():
    ids = [case["id"] for case in [*ALL, *MORE]]
    assert len(ids) == len(set(ids))
    for case in MORE:
        found = compare(case["text"], case["text"], [Detail(d["value"], tuple(d["accept"])) for d in case["details"]])
        assert not found.changed and found.word_edits == 0
        if case["language"] != "en-IN":  # Vowel signs must not split a word in two.
            assert found.words <= len(case["text"].split())
