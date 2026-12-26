"""Coaching report route. Sarvam is faked, so nothing here uses credits."""
import sqlite3

import pytest
from app import sessions
from app.routes.scenarios import delayed_order
from test_turns import Browser, body, browser, sarvam  # noqa: F401  (shared fixtures)


@pytest.fixture
def finished(browser, sarvam):  # noqa: F811
    sarvam.scores |= dict.fromkeys(delayed_order().playbook.checks, 0.9) | {"wrong_facts": 0.1, "breaks_rules": 0.1}
    sarvam.answer = "Sorry, आपको wait करना पड़ा।"
    assert browser.post(body()).status_code == 200
    assert browser.request("POST", browser.url + "/finish").status_code == 200
    sarvam.requests.clear()
    return browser


def report(client):
    return client.request("POST", client.url + "/report")


def test_report_says_what_each_reply_did(browser, sarvam):  # noqa: F811
    sarvam.scores |= dict.fromkeys(delayed_order().playbook.checks, 0.1) | {"helps": 0.1}
    browser.post(body(reply="Sorry"))
    sarvam.scores["dismissive"] = 0.9
    browser.post(body(version=1, reply="Wait karo"))
    browser.request("POST", browser.url + "/finish")
    first, second = report(browser).json()["moments"]
    assert first == {"reply": 1, "text": "Sorry", "previous": "Frustrated", "mood": "Frustrated",
                     "reason": "unchanged", "missing": ["Started to help"]}
    assert (second["text"], second["reason"]) == ("Wait karo", "worsened")


def attempts():
    with sessions.transaction() as (db, _):
        return db.execute("SELECT attempts FROM usage").fetchone()[0]


def test_report_is_scored_once_and_saved(finished, sarvam):  # noqa: F811
    first = report(finished)
    assert first.status_code == 200, first.text
    data = first.json()
    assert (data["score"], data["points"], data["max_points"]) == (100, 20, 20)
    assert data["criteria"][0]["quotes"] == [{"reply": 1, "text": body()["reply"]}]
    assert data["improvement"]["text"] == sarvam.answer
    assert attempts() == 2
    sarvam.requests.clear()
    assert report(finished).json() == data
    assert sarvam.requests == {}
    assert attempts() == 2


def test_needs_a_finished_conversation_with_a_reply(browser, sarvam):  # noqa: F811
    assert report(browser).status_code == 409
    browser.request("POST", browser.url + "/finish")
    assert report(browser).status_code == 409
    assert sarvam.requests == {}


def test_only_the_owner_can_ask(finished, sarvam):  # noqa: F811
    stranger = Browser()
    stranger.url = finished.url
    assert report(stranger).status_code == 404
    assert sarvam.requests == {}


def test_failure_counts_hides_details_and_can_be_retried(finished, sarvam):  # noqa: F811
    sarvam.failures["/v2/systemone"] = 500
    response = report(finished)
    assert response.status_code == 502
    assert "private" not in response.text
    assert attempts() == 2
    sarvam.failures.clear()
    assert report(finished).status_code == 200


def test_limits_apply(finished, sarvam, monkeypatch):  # noqa: F811
    monkeypatch.setenv("LIVE_TURN_LIMIT", "1")
    assert report(finished).status_code == 429
    monkeypatch.setenv("LIVE_TURN_LIMIT", "0")
    assert report(finished).status_code == 503
    assert sarvam.requests == {}


def test_reports_expire_with_their_session(finished, monkeypatch, tmp_path):
    assert report(finished).status_code == 200
    now = sessions.time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + sessions.HOUR + sessions.LEASE_SECONDS)
    assert report(finished).status_code == 404
    with sqlite3.connect(tmp_path / "session.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM reports").fetchone()[0] == 0
