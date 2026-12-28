import asyncio
import base64
import io
import json
import sqlite3
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import httpx
import pytest
import voice_engine
from app import sessions
from app.main import app
from app.routes import turns
from app.routes.scenarios import delayed_order, support_scenarios
from emotion_engine import THRESHOLD

URL = "/api/scenarios/delayed-order/turns"
WAV = b"RIFF" + bytes(40)
OPENING = delayed_order().turns[0].speech
ANSWER = "Order ID RH-2048 है।"


class FakeSarvam:
    """Stands in for the network, so no test can reach Sarvam or use credits."""

    def __init__(self):
        self.scores = {"acknowledgement": 0.9, "next_step": 0.1, "dismissive": 0.1, "limits_broken": 0.1,
                       "helps": 0.9}
        self.answer = ANSWER
        self.transcript = TRANSCRIPT
        self.failures = {}
        self.broken_model = None
        self.requests = {}

    def __call__(self, request):
        assert request.url.host == "api.sarvam.ai"
        assert request.headers["api-subscription-key"] == "test"
        path = request.url.path
        spoken = path == "/speech-to-text"
        self.requests[path] = request.content if spoken else json.loads(request.content)
        if path in self.failures:
            return httpx.Response(self.failures[path], text="private")
        if path == "/text-to-speech" and self.requests[path]["model"] == self.broken_model:
            return httpx.Response(500, text="private")
        return httpx.Response(200, json={
            "/speech-to-text": {"transcript": self.transcript},
            "/v2/systemone": {"answers": {name: {"noul": score} for name, score in self.scores.items()}},
            "/v2/chat/completions": {"choices": [
                {"message": {"content": self.answer}, "finish_reason": "stop"}
            ]},
            "/text-to-speech": {"audios": [base64.b64encode(WAV).decode()]},
        }[path])


@pytest.fixture(autouse=True)
def sarvam(monkeypatch, tmp_path):
    fake = FakeSarvam()
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    monkeypatch.setenv("LIVE_DB_PATH", str(tmp_path / "session.sqlite3"))
    monkeypatch.setenv("LIVE_TURN_LIMIT", "20")
    monkeypatch.setenv("LIVE_BUDGET_MILLICREDITS", "2000")
    monkeypatch.setenv("LIVE_TURN_MILLICREDITS", "100")
    monkeypatch.setenv("LIVE_CLIENT_HOURLY", "12")
    monkeypatch.setenv("LIVE_PEER_HOURLY", "60")
    monkeypatch.setenv("LIVE_SECURE_COOKIE", "0")

    def client():
        with httpx.Client(transport=httpx.MockTransport(fake)) as fake_client:
            yield fake_client

    monkeypatch.setitem(app.dependency_overrides, turns.get_client, client)
    monkeypatch.setattr(turns, "OPENINGS", {})
    return fake


class Browser:
    def __init__(self, peer="127.0.0.1"):
        self.peer = peer
        self.cookies = httpx.Cookies()

    def request(self, method, path, **kwargs):
        async def send():
            transport = httpx.ASGITransport(app=app, client=(self.peer, 80))
            async with httpx.AsyncClient(transport=transport, base_url="http://test",
                                         cookies=self.cookies) as client:
                response = await client.request(method, path, **kwargs)
                self.cookies.update(response.cookies)
                return response
        return asyncio.run(send())

    def start(self):
        response = self.request("POST", "/api/sessions")
        assert response.status_code == 201, response.text
        self.url = "/api/sessions/" + response.json()["id"]
        return response.json()

    def post(self, payload):
        return self.request("POST", self.url + "/turns", json=payload)

    def get(self):
        return self.request("GET", self.url).json()


@pytest.fixture
def browser(sarvam):
    instance = Browser()
    instance.start()
    return instance


def body(**changes):
    return {"version": 0, "reply": "Sorry, aapko wait karna pada. Order ID share kar sakte hain?",
            **changes}


def test_turn_improves_mood_and_speaks(browser, sarvam):
    response = browser.post(body())
    assert response.status_code == 200
    data = response.json()
    assert data["text"] == ANSWER
    assert (data["previous_mood"], data["mood"], data["reason"]) == ("Frustrated", "Neutral", "improved")
    assert data["probabilities"] == sarvam.scores
    assert data["threshold"] == THRESHOLD
    assert base64.b64decode(data["speech"]["audio_base64"]) == WAV
    assert data["speech"]["model"] == "bulbul:v4-flash"
    assert data["speech"]["is_fallback"] is False
    assert data["timings_ms"].keys() == {"decision", "dialogue", "speech"}
    assert data["finished"] is False
    assert sarvam.requests["/text-to-speech"]["text"] == ANSWER


def test_dialogue_uses_scenario_new_mood_and_history(browser, sarvam):
    assert browser.post(body()).status_code == 200
    assert browser.post(body(version=1)).status_code == 200
    request = sarvam.requests["/v2/chat/completions"]
    assert request["model"] == "sarvam-105b-conversations"
    messages = request["messages"]
    system = messages[0]["content"]
    assert all(text in system for text in ("Rohan", "₹1,499", "RH-2048", "calmed down"))
    assert [message["role"] for message in messages] == [
        "system", "user", "assistant", "user", "assistant", "user"
    ]
    assert messages[2]["content"] == OPENING
    assert messages[-1]["content"] == body()["reply"]
    assert ANSWER in sarvam.requests["/v2/systemone"]["state"]


def test_customer_never_receives_agent_only_facts(browser, sarvam):
    hidden = [fact.value for fact in delayed_order().facts if fact.agent_only]
    assert hidden == ["With the courier, no confirmed delivery date"]
    browser.post(body())
    prompt = json.dumps(sarvam.requests["/v2/chat/completions"], ensure_ascii=False)
    assert "Delivery status" not in prompt
    assert "courier" not in prompt.lower()


def test_customer_learns_the_status_once_the_agent_says_it(browser, sarvam):
    browser.post(body(reply="Order courier ke paas hai."))
    messages = sarvam.requests["/v2/chat/completions"]["messages"]
    assert "courier" in messages[-1]["content"]
    assert "courier" not in messages[0]["content"].lower()


def test_finishes_when_relieved(browser, sarvam):
    sarvam.scores["next_step"] = 0.9
    assert browser.post(body()).status_code == 200
    data = browser.post(body(version=1)).json()
    assert browser.post(body(version=2)).status_code == 409
    assert (data["mood"], data["finished"]) == ("Relieved", True)


def test_finishes_at_the_reply_cap(browser):
    for version in range(sessions.MAX_REPLIES):
        data = browser.post(body(version=version)).json()
    assert browser.post(body(version=sessions.MAX_REPLIES)).status_code == 409
    assert data["finished"] is True
    assert data["mood"] != "Relieved"


def test_speech_failure_still_returns_text(browser, sarvam):
    sarvam.failures["/text-to-speech"] = 500
    response = browser.post(body())
    assert response.status_code == 200
    assert response.json()["text"] == ANSWER
    assert response.json()["speech"] is None


@pytest.mark.parametrize("path", ["/v2/systemone", "/v2/chat/completions"])
def test_provider_failure_stops_the_turn_without_details(browser, sarvam, path):
    sarvam.failures[path] = 500
    response = browser.post(body())
    assert response.status_code == 502
    assert response.json() == {"detail": "The live turn failed. Try again."}
    assert "/text-to-speech" not in sarvam.requests


@pytest.mark.parametrize("answer", ["Order ID RH-9999 है।", "मेरा ₹1,999 का order है।"])
def test_rejects_changed_facts_before_speech(browser, sarvam, answer):
    sarvam.answer = answer
    assert browser.post(body()).status_code == 502
    assert "/text-to-speech" not in sarvam.requests


def test_customer_may_repeat_an_id_the_agent_got_wrong(browser, sarvam):
    sarvam.answer = "RH-2084 नहीं, RH-2048।"
    assert browser.post(body(reply="Kya ID RH-2084 hai?")).status_code == 200


@pytest.mark.parametrize(("name", "value"), [
    ("LIVE_TURN_LIMIT", None), ("LIVE_TURN_LIMIT", "0"), ("LIVE_TURN_LIMIT", "many"), ("SARVAM_API_KEY", " "),
])
def test_disabled_unless_configured(browser, sarvam, monkeypatch, name, value):
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)
    assert browser.post(body()).status_code == 503
    assert not sarvam.requests


def test_limit_counts_failed_turns(browser, sarvam, monkeypatch):
    monkeypatch.setenv("LIVE_TURN_LIMIT", "2")
    sarvam.failures["/v2/systemone"] = 500
    assert [browser.post(body()).status_code for _ in range(3)] == [502, 502, 429]


@pytest.mark.parametrize("changes", [
    {"reply": "  "},
    {"reply": "a" * 501},
    {"mood": "Furious"},
    {"history": []},
    {"history": [{"speaker": "agent", "text": "Hello"}]},
    {"mood": "Relieved"},
    {"history": [{"speaker": "customer", "text": OPENING}]},
    {"version": -1},
    {"extra": True},
])
def test_invalid_requests_use_no_credits(browser, sarvam, changes):
    assert browser.post(body(**changes)).status_code == 422
    assert not sarvam.requests
    assert browser.get()["version"] == 0


def test_availability_follows_settings_and_budget(browser, sarvam, monkeypatch):
    def available():
        return browser.request("GET", URL).json()["available"]

    assert available()
    monkeypatch.setenv("LIVE_TURN_LIMIT", "1")
    browser.post(body())
    assert not available()
    monkeypatch.setenv("LIVE_TURN_LIMIT", "5")
    assert available()
    monkeypatch.setenv("SARVAM_API_KEY", "")
    assert not available()


@pytest.mark.parametrize("answer", [
    "हाँ, मेरा order ID RH-2084 है।", "ID RH-2048-A है।", "मेरा order 1999 रुपये का है।",
    "मेरा order १९९९ रुपए का है।", "₹1,999 का order है।", "Order ID RH-20480 है।",
    "Order ID RH-2048B", "मेरा order Rs. 1999 है।", "मेरा order 1,999 rupees का है।",
])
def test_learner_errors_never_become_authoritative(browser, sarvam, answer):
    sarvam.answer = answer
    response = browser.post(body(reply="ID RH-2084? ₹1,999?"))
    assert response.status_code == 502
    assert "/text-to-speech" not in sarvam.requests
    assert browser.get()["version"] == 0


@pytest.mark.parametrize("answer", ["₹1,499", "1499 रुपये", "१४९९ रुपए", "INR 1499.00"])
def test_equivalent_prices_are_valid(browser, sarvam, answer):
    sarvam.answer = f"मेरा order {answer} का है।"
    assert browser.post(body()).status_code == 200


def test_earlier_agent_error_not_trusted(browser, sarvam):
    assert browser.post(body(reply="Is it RH-9999?")).status_code == 200
    sarvam.answer = "RH-9999 है।"
    assert browser.post(body(version=1)).status_code == 502


def test_isolation_finish_and_replay(browser, sarvam):
    other = Browser()
    other.url = browser.url
    assert other.request("GET", other.url).status_code == 404
    assert other.post(body()).status_code == 404
    assert other.request("POST", other.url + "/finish").status_code == 404
    assert other.request("POST", URL, json=body()).status_code == 405
    assert not sarvam.requests
    assert browser.post(body()).status_code == 200
    assert browser.get()["mood"] == "Neutral"
    assert len(browser.get()["history"]) == 3
    sarvam.requests.clear()
    assert browser.post(body()).status_code == 409
    assert browser.request("POST", browser.url + "/finish").json()["finished"]
    assert browser.post(body(version=1)).status_code == 409
    assert not sarvam.requests


def test_reservation_survives_failure_and_database_reopen(browser, sarvam, monkeypatch, tmp_path):
    monkeypatch.setenv("LIVE_BUDGET_MILLICREDITS", "199")
    sarvam.failures["/v2/systemone"] = 500
    assert browser.post(body()).status_code == 502
    with sqlite3.connect(tmp_path / "session.sqlite3") as db:
        assert db.execute("SELECT attempts,reserved FROM usage").fetchone() == (1, 100)
    assert browser.get()["version"] == 0
    assert browser.post(body()).status_code == 429
    assert Browser("192.0.2.1").request("POST", "/api/sessions").status_code == 429


@pytest.mark.parametrize("name", ["LIVE_BUDGET_MILLICREDITS", "LIVE_TURN_MILLICREDITS",
                                 "LIVE_PEER_HOURLY", "LIVE_CLIENT_HOURLY"])
def test_invalid_limits_fail_closed(browser, sarvam, monkeypatch, name):
    monkeypatch.setenv(name, "bad")
    assert browser.post(body()).status_code == 503
    assert not sarvam.requests


def test_client_throttle_spans_sessions_and_expires(browser, monkeypatch):
    monkeypatch.setenv("LIVE_CLIENT_HOURLY", "1")
    first_url = browser.url
    second = browser.start()
    assert second["version"] == 0
    assert browser.post(body()).status_code == 200
    assert browser.post(body(version=1)).status_code == 429
    browser.url = first_url
    assert browser.post(body()).status_code == 429
    assert browser.request("POST", "/api/sessions").status_code == 429
    now = sessions.time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + 3601)
    assert browser.request("GET", browser.url).status_code == 404
    browser.start()
    assert browser.post(body()).status_code == 200


def test_peer_limit_across_fresh_cookies(browser, monkeypatch):
    monkeypatch.setenv("LIVE_PEER_HOURLY", "1")
    assert browser.post(body()).status_code == 200
    assert Browser().request("POST", "/api/sessions").status_code == 429
    assert Browser("192.0.2.1").start()["version"] == 0


def test_only_one_inflight_and_atomic_global_cap(browser, monkeypatch):
    monkeypatch.setenv("LIVE_TURN_LIMIT", "1")
    other = Browser()
    other.start()
    entered, resume = Event(), Event()
    original = turns.run_turn

    def pause(*args, **kwargs):
        entered.set()
        assert resume.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(turns, "run_turn", pause)
    with ThreadPoolExecutor() as pool:
        pending = pool.submit(browser.post, body())
        try:
            assert entered.wait(5)
            assert browser.post(body()).status_code == 409
            assert browser.request("POST", browser.url + "/finish").status_code == 409
            assert other.post(body()).status_code == 429
        finally:
            resume.set()
        assert pending.result().status_code == 200


def test_fresh_api_process_recovers_session_and_enforces_budget(browser, monkeypatch):
    monkeypatch.setenv("LIVE_TURN_LIMIT", "1")
    assert browser.post(body()).status_code == 200
    # A new interpreter imports the API again with the same temporary SQLite path.
    script = """
import asyncio, sys, httpx
from app.main import app
from app.routes.turns import COOKIE, get_client

def offline():
    def unexpected(request):
        raise AssertionError("Budget must block provider calls")
    with httpx.Client(transport=httpx.MockTransport(unexpected)) as client:
        yield client

app.dependency_overrides[get_client] = offline

async def check():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test", cookies={COOKIE: sys.argv[2]}) as c:
        state = (await c.get(sys.argv[1])).json()
        assert state["version"] == 1 and state["mood"] == "Neutral"
        assert len(state["history"]) == 3
        r = await c.post(sys.argv[1] + "/turns", json={"version": 1, "reply": "Thanks"})
        assert r.status_code == 429

asyncio.run(check())
"""
    subprocess.run([sys.executable, "-c", script, browser.url, browser.cookies[turns.COOKIE]],
                   cwd=Path(__file__).resolve().parents[2] / "apps/api", check=True, timeout=15)


def test_failed_attempt_can_retry_same_version(browser, sarvam):
    sarvam.failures["/v2/systemone"] = 500
    assert browser.post(body()).status_code == 502
    sarvam.failures.clear()
    assert browser.post(body()).status_code == 200
    assert browser.get()["version"] == 1


def test_storage_failure_blocks_calls(browser, monkeypatch, tmp_path, sarvam):
    monkeypatch.setenv("LIVE_DB_PATH", str(tmp_path))
    assert browser.post(body()).status_code == 503
    assert not sarvam.requests


def test_stale_worker_cannot_overwrite_recovered_session(monkeypatch):
    owner = sessions.Client("owner", "peer")
    limits = sessions.Limits.configured()
    sid = sessions.start(owner, limits, delayed_order().turns[0])["id"]
    state, abandoned = sessions.reserve(sid, 0, owner, limits)
    now = sessions.time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + sessions.LEASE_SECONDS + 1)
    _, current = sessions.reserve(sid, 0, owner, limits)
    sessions.release(sid, current, {**state, "mood": "Neutral"})
    with pytest.raises(sessions.HTTPException) as error:
        sessions.release(sid, abandoned, state)
    assert error.value.status_code == 409
    with sessions.transaction() as (db, _):
        assert sessions.read(db, sid, owner)["mood"] == "Neutral"
        assert db.execute("SELECT attempts FROM usage").fetchone()[0] == 2


TRANSCRIPT = "Sorry, आपको wait करना पड़ा।"


def recording(seconds=1.0, *, rate=16000, channels=1, width=2, level=5000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as clip:
        clip.setnchannels(channels)
        clip.setsampwidth(width)
        clip.setframerate(rate)
        sample = level.to_bytes(2, "little", signed=True) if width == 2 else b"\x90"
        clip.writeframes(sample * int(seconds * rate) * channels)
    return buffer.getvalue()


def speak(browser, audio, version=0, content_type="audio/wav"):
    return browser.request("POST", f"{browser.url}/turns/audio?version={version}",
                           content=audio, headers={"content-type": content_type})


def test_spoken_turn_uses_the_transcript(browser, sarvam):
    audio = recording()
    response = speak(browser, audio)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["history"][1] == {"speaker": "agent", "text": TRANSCRIPT}
    assert data["mood"] == "Neutral"
    assert data["timings_ms"].keys() == {"transcription", "decision", "dialogue", "speech"}
    assert audio in sarvam.requests["/speech-to-text"]
    assert TRANSCRIPT in sarvam.requests["/v2/systemone"]["state"]
    assert sarvam.requests["/v2/chat/completions"]["messages"][-1]["content"] == TRANSCRIPT
    assert browser.get()["history"] == data["history"]


@pytest.mark.parametrize(("audio", "content_type", "status"), [
    (recording(), "audio/webm", 415),
    (b"", "audio/wav", 422),
    (b"RIFF" + bytes(40), "audio/wav", 422),
    (recording(channels=2), "audio/wav", 422),
    (recording(width=1), "audio/wav", 422),
    (recording(rate=96000), "audio/wav", 422),
    (recording(30.1), "audio/wav", 422),
    (recording(0.1), "audio/wav", 422),
    (recording(level=0), "audio/wav", 422),
    (bytes(3 * 1024 * 1024 + 1), "audio/wav", 413),
])
def test_bad_recordings_use_no_credits(browser, sarvam, tmp_path, audio, content_type, status):
    assert speak(browser, audio, content_type=content_type).status_code == status
    assert not sarvam.requests
    with sqlite3.connect(tmp_path / "session.sqlite3") as db:
        assert db.execute("SELECT attempts FROM usage").fetchone() == (0,)


def test_a_full_length_recording_is_accepted(browser):
    assert speak(browser, recording(30, rate=48000)).status_code == 200


def test_unrecognised_speech_can_be_retried(browser, sarvam):
    sarvam.transcript = " "
    response = speak(browser, recording())
    assert response.status_code == 422
    assert "No words" in response.json()["detail"]
    assert "/v2/systemone" not in sarvam.requests
    sarvam.transcript = TRANSCRIPT
    assert speak(browser, recording()).status_code == 200


def test_transcription_failure_hides_details(browser, sarvam):
    sarvam.failures["/speech-to-text"] = 500
    response = speak(browser, recording())
    assert response.status_code == 502
    assert response.json() == {"detail": "The live turn failed. Try again."}


def test_spoken_turns_share_the_session_rules(browser, sarvam, monkeypatch):
    other = Browser()
    other.url = browser.url
    assert speak(other, recording()).status_code == 404
    assert speak(browser, recording(), version=1).status_code == 409
    monkeypatch.setenv("LIVE_TURN_LIMIT", "1")
    assert speak(browser, recording()).status_code == 200
    assert speak(browser, recording(), version=1).status_code == 429


def test_every_stage_fits_inside_the_proxy_timeout():
    total = (voice_engine.LISTEN_TIMEOUT + voice_engine.PRISM_TIMEOUT
             + voice_engine.CHAT_TIMEOUT + voice_engine.LIVE_FLASH.timeout)
    assert total < 30


def test_samples_need_every_clip(browser, monkeypatch, tmp_path):
    folder = tmp_path / "customer-support"
    (folder / "samples").mkdir(parents=True)
    source = Path(__file__).resolve().parents[2] / "scenarios/customer-support/delayed-order.json"
    (folder / "delayed-order.json").write_text(source.read_text())
    monkeypatch.setenv("SCENARIOS_DIR", str(tmp_path))
    samples = "/api/scenarios/delayed-order/samples/"

    (folder / "samples/delayed-order-1.wav").write_bytes(recording())
    assert browser.request("GET", URL).json() == {"available": True, "samples": 0, "languages": [], "retry_after": None, "used_up": False}
    assert browser.request("GET", samples + "1").status_code == 404

    (folder / "samples/delayed-order-2.wav").write_bytes(recording(2))
    status = browser.request("GET", URL).json()
    assert (status["samples"], status["languages"]) == (2, ["hi-IN"])
    assert browser.request("GET", samples + "1?language=ta-IN").status_code == 404
    response = browser.request("GET", samples + "2")
    assert response.headers["content-type"] == "audio/wav"
    assert speak(browser, response.content).status_code == 200
    assert browser.request("GET", samples + "3").status_code == 404
    assert browser.request("GET", samples + "0").status_code == 404


@pytest.mark.parametrize("written", ["RH2048", "RH 2048", "rh2048", "RH–2048", "RH-2048"])
def test_order_id_is_restored_in_speech_and_replies(browser, sarvam, written):
    sarvam.transcript = f"{written} मिल गया।"
    sarvam.answer = f"हाँ, {written} है।"
    data = speak(browser, recording()).json()
    assert data["history"][1]["text"] == "RH-2048 मिल गया।"
    assert data["text"] == "हाँ, RH-2048 है।"
    assert sarvam.requests["/text-to-speech"]["text"] == "हाँ, RH-2048 है।"


@pytest.mark.parametrize("wrong", ["RH2084", "RH20480", "XRH2048", "RH2048B", "RH 9999"])
def test_wrong_ids_are_not_corrected(browser, sarvam, wrong):
    sarvam.transcript = f"{wrong} मिल गया।"
    data = speak(browser, recording()).json()
    assert data["history"][1]["text"] == f"{wrong} मिल गया।"
    sarvam.answer = f"हाँ, {wrong} है।"
    assert speak(browser, recording(), version=1).status_code == 502


def usage():
    with sessions.transaction() as (db, _):
        return tuple(db.execute("SELECT attempts, reserved FROM usage").fetchone())


def test_customer_opening_is_paid_for_once(browser, sarvam):
    first = browser.request("POST", browser.url + "/opening")
    assert base64.b64decode(first.json()["audio_base64"]) == WAV
    assert sarvam.requests["/text-to-speech"]["text"] == OPENING
    assert usage() == (0, 100)
    sarvam.requests.clear()
    other = Browser()
    other.start()
    assert other.request("POST", other.url + "/opening").json() == first.json()
    assert sarvam.requests == {} and usage() == (0, 100)


def test_failed_opening_keeps_the_conversation(browser, sarvam):
    sarvam.failures["/text-to-speech"] = 500
    response = browser.request("POST", browser.url + "/opening")
    assert response.status_code == 502 and "private" not in response.text
    assert browser.request("POST", browser.url + "/opening").status_code == 409  # One paid try per session.
    sarvam.failures.clear()
    assert browser.post({"version": 0, "reply": "Sorry"}).status_code == 200


def test_opening_respects_owner_and_budget(browser, sarvam, monkeypatch):
    assert Browser().request("POST", browser.url + "/opening").status_code == 404
    monkeypatch.setenv("LIVE_BUDGET_MILLICREDITS", "99")
    assert browser.request("POST", browser.url + "/opening").status_code == 429
    assert sarvam.requests == {}


@pytest.fixture
def beta(monkeypatch):
    monkeypatch.setenv("VOICELAB_BETA_MODEL", "secret-model")
    monkeypatch.setenv("VOICELAB_BETA_MOODS", json.dumps({"Frustrated": "(cross) ", "Neutral": ""}))
    monkeypatch.setenv("VOICELAB_SPEAKER", "secret-speaker")


def test_the_customer_speaks_with_the_beta_voice_in_the_current_mood(beta, browser, sarvam):
    opening = browser.request("POST", browser.url + "/opening")
    sent = sarvam.requests["/text-to-speech"]
    assert (sent["model"], sent["speaker"], sent["text"]) == ("secret-model", "secret-speaker", "(cross) " + OPENING)
    turn = browser.post({"version": 0, "reply": "Sorry"})
    assert turn.json()["mood"] == "Neutral"
    assert sarvam.requests["/text-to-speech"]["text"] == ANSWER
    for response in (opening, turn, browser.request("GET", browser.url)):
        assert "secret" not in response.text and "cross" not in response.text
    assert opening.json()["model"] == turn.json()["speech"]["model"] == "Beta"


def test_flash_backs_up_the_beta_voice(beta, browser, sarvam, caplog):
    sarvam.broken_model = "secret-model"
    speech = browser.request("POST", browser.url + "/opening").json()
    assert (speech["model"], speech["is_fallback"]) == ("bulbul:v4-flash", True)
    assert sarvam.requests["/text-to-speech"]["speaker"] == "secret-speaker"  # Still sounds like the same person.
    assert turns.OPENINGS == {}  # The next visitor gets another chance to hear Beta.
    sarvam.failures["/text-to-speech"] = 500
    assert browser.post({"version": 0, "reply": "Sorry"}).json()["speech"] is None
    assert "Beta: HTTP 500" in caplog.text and "secret" not in caplog.text


def test_interviews_and_bad_settings_keep_flash(beta, browser, monkeypatch):
    interview = {"scenario": delayed_order().model_dump()}
    assert turns.session_voice(interview) == (turns.INTERVIEWER, (voice_engine.LIVE_FLASH,))
    monkeypatch.setenv("VOICELAB_BETA_MOODS", "not json")
    assert browser.post(body()).json()["speech"]["model"] == "bulbul:v4-flash"


def rules(sarvam):
    return sarvam.requests["/v2/chat/completions"]["messages"][0]["content"]


def test_the_customer_pushes_back_only_after_a_weak_reply(browser, sarvam):
    pushback = delayed_order().playbook.pushback
    browser.post(body())
    assert not any(rule in rules(sarvam) for rule in pushback.values())
    for version, (score, reason) in enumerate([("next_step", "unchanged"), ("limits_broken", "limits_broken"),
                                               ("dismissive", "worsened")], 1):
        sarvam.scores |= {"next_step": 0.1, "limits_broken": 0.1, "dismissive": 0.1}
        sarvam.scores[score] = 0.1 if score == "next_step" else 0.9
        assert browser.post(body(version=version)).json()["reason"] == reason
        assert pushback[reason] in rules(sarvam)


def test_relief_needs_the_order_id(browser, sarvam):
    sarvam.scores["next_step"] = 0.9
    sarvam.answer = "ठीक है।"
    browser.post(body())
    vague = browser.post(body(version=1, reply="Aaj 5 baje tak update dunga.")).json()
    assert (vague["mood"], vague["reason"], vague["finished"]) == ("Neutral", "unidentified", False)
    named = browser.post(body(version=2, reply="RH-2048 ka update aaj 5 baje tak dunga.")).json()
    assert (named["mood"], named["finished"]) == ("Relieved", True)


def test_an_unsolved_call_ends_unhappily(browser, sarvam):
    closing = delayed_order().playbook.closing
    sarvam.scores["helps"] = sarvam.scores["acknowledgement"] = 0.1
    for version in range(sessions.MAX_REPLIES):
        data = browser.post(body(version=version)).json()
        assert (closing in rules(sarvam)) is (version == sessions.MAX_REPLIES - 1)
    assert (data["mood"], data["finished"]) == ("Frustrated", True)


def test_the_customer_holds_the_order_id_until_the_agent_starts_to_help(browser, sarvam):
    sarvam.answer = "मुझे sorry नहीं चाहिए।"
    sarvam.scores["helps"] = 0.1
    browser.post(body(reply="Sorry"))
    assert "RH-2048" not in rules(sarvam)
    sarvam.scores["helps"] = 0.9
    browser.post(body(version=1, reply="Order ID?"))
    assert "RH-2048" in rules(sarvam)


def test_limits_say_when_they_reset(browser, monkeypatch):
    monkeypatch.setenv("LIVE_CLIENT_HOURLY", "2")
    start = sessions.time.time()
    for version, minutes in enumerate((0, 10)):
        monkeypatch.setattr(sessions.time, "time", lambda: start + minutes * 60)
        assert browser.post(body(version=version)).status_code == 200
    monkeypatch.setattr(sessions.time, "time", lambda: start + 20 * 60)
    refused = browser.post(body(version=2))
    # The first reply leaves the rolling hour 40 minutes from now.
    assert (refused.status_code, refused.headers["retry-after"]) == (429, "2400")
    status = browser.request("GET", URL).json()
    assert (status["available"], status["retry_after"], status["used_up"]) == (False, 2400, False)
    monkeypatch.setattr(sessions.time, "time", lambda: start + 3600)
    assert browser.request("GET", URL).json()["available"]


def test_the_total_limit_has_no_reset_time(browser, monkeypatch):
    monkeypatch.setenv("LIVE_TURN_LIMIT", "1")
    browser.post(body())
    refused = browser.post(body(version=1))
    assert refused.status_code == 429 and "retry-after" not in refused.headers
    status = browser.request("GET", URL).json()
    assert (status["available"], status["retry_after"], status["used_up"]) == (False, None, True)


@pytest.mark.parametrize("language", ["en-IN", "ta-IN", "te-IN", "bn-IN", "gu-IN", "kn-IN", "pa-IN", "ml-IN", "od-IN", "mr-IN"])
def test_the_quick_test_runs_in_every_language(beta, browser, sarvam, language):
    scenario = support_scenarios()[language]
    started = browser.request("POST", "/api/sessions", json={"language": language}).json()
    browser.url = "/api/sessions/" + started["id"]
    assert started["history"][0]["text"] == scenario.turns[0].speech
    sarvam.answer = scenario.turns[1].speech
    data = speak(browser, recording()).json()
    assert (data["text"], data["language"]) == (scenario.turns[1].speech, language)
    rules = sarvam.requests["/v2/chat/completions"]["messages"][0]["content"]
    assert scenario.playbook.dialogue_rules[2] in rules and "Write Hindi words" not in rules
    spoken = sarvam.requests["/text-to-speech"]
    assert (spoken["language_code"], spoken["speaker"], spoken["model"]) == (language, "secret-speaker", "secret-model")
    # Flash needs a speaker of the language to back it up.
    sarvam.broken_model = "secret-model"
    assert browser.post(body(version=1)).json()["speech"]["is_fallback"]
    spoken = sarvam.requests["/text-to-speech"]
    assert (spoken["language_code"], spoken["speaker"], spoken["model"]) == (language, turns.CUSTOMERS[language], "bulbul:v4-flash")


def test_unknown_languages_are_refused(browser):
    assert browser.request("POST", "/api/sessions", json={"language": "fr-FR"}).status_code == 422
    assert browser.request("POST", "/api/sessions").json()["language"] == "hi-IN"


@pytest.mark.parametrize("answer", [
    "RH-2048-এর কী হল?", "RH-2048க்கு என்ன ஆச்சு?", "என்னோட 1,499 ரூபாய்க்கு என்ன ஆச்சு?", "నా ₹1,499కి ఏమైంది?", "আমার 1,499 টাকার order!",
    "મારા 1,499 રૂપિયાનું શું?", "ನನ್ನ 1,499 ರೂಪಾಯಿಗೆ ಏನಾಯ್ತು?", "ਮੇਰੇ 1,499 ਰੁਪਏ ਦਾ ਕੀ?",
    "എന്റെ 1,499 രൂപയ്ക്ക് എന്ത് പറ്റി?", "ମୋର 1,499 ଟଙ୍କାର କଣ ହେଲା?", "माझ्या 1,499 रुपयांचं काय झालं?",
])
def test_word_endings_do_not_hide_correct_facts(browser, sarvam, answer):
    sarvam.answer = answer
    assert browser.post(body()).status_code == 200


@pytest.mark.parametrize("answer", ["RH-2049-এর কী হল?", "1,599 ரூபாய்க்கு என்ன ஆச்சு?", "నా ₹1,599కి ఏమైంది?", "আমার 1,599 টাকার order!",
                                    "મારા 1,599 રૂપિયાનું શું?", "ನನ್ನ 1,599 ರೂಪಾಯಿಗೆ ಏನಾಯ್ತು?", "ਮੇਰੇ 1,599 ਰੁਪਏ ਦਾ ਕੀ?",
                                    "എന്റെ 1,599 രൂപയ്ക്ക് എന്ത് പറ്റി?", "ମୋର 1,599 ଟଙ୍କାର କଣ ହେଲା?", "माझ्या 1,599 रुपयांचं काय झालं?"])
def test_wrong_facts_are_refused_in_every_language(browser, sarvam, answer):
    sarvam.answer = answer
    assert browser.post(body()).status_code == 502
