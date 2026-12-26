import io
import json
import sqlite3
import zipfile

import httpx
import pytest
from app import documents, sessions
from app.routes.scenarios import delayed_order, get_scenarios_dir
from contracts.interview import Job, Match, Resume
from evaluation_engine.resume import CREDIT
from pypdf import PdfWriter
from test_turns import Browser, FakeSarvam, sarvam  # noqa: F401  The fixture keeps every test offline.

URL = "/api/interviews"
JOB_TEXT = "We need a data analyst with strong SQL who can explain results to managers."
EXTRACTED = {
    "summary": "Analyst. Call +91 98765 43210 or write to asha@example.com",
    "skills": [{"name": "SQL"}, {"name": "SQL"}, {"name": None}, "bad"],
    "work": [{"title": "Data Analyst", "organisation": "Acme", "period": "2021 to 2024", "details": [
                 {"text": "Built 12 dashboards."}, {"text": None}, "bad", {"text": "Cut reporting time by half"}]},
             {"title": None, "details": "Dropped, because it has no title."}],
    "projects": None,
    "education": [{"name": "BSc Statistics"}],
}
JOB = {"title": "Data Analyst", "requirements": [
    {"text": "SQL", "must_have": True}, {"text": "Explaining results", "must_have": True}, {"text": "Python", "must_have": False}]}


def pdf(pages=1, password=None):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(100, 100)
    if password:
        writer.encrypt(password)
    file = io.BytesIO()
    writer.write(file)
    return file.getvalue()


def docx(words=100, size=0):
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "<w:p>" + "word " * words + "</w:p>" + " " * size)
    return file.getvalue()


class FakeDocuments:
    """Adds Document AI to the fake Sarvam service."""

    def __init__(self, turns: FakeSarvam):
        self.turns, self.status, self.result = turns, "completed", EXTRACTED
        self.job, self.pairs, self.scores = json.dumps(JOB), "R1 L2\nR2 L3\nR3 none", {}
        self.calls = []

    def __call__(self, request):
        path = request.url.path
        self.calls.append(path)
        if path in self.turns.failures:
            return httpx.Response(self.turns.failures[path], text="private")
        if path == "/doc-ai/v1/job/extract":
            self.upload = request.content
            return httpx.Response(201, json={"job_id": "job_1", "status": "pending"})
        if path.endswith("/status"):
            return httpx.Response(200, json={"status": self.status})
        if path.endswith("/results"):
            return httpx.Response(200, json={"result": self.result})
        body = json.loads(request.content)
        if path == "/v2/systemone":
            self.prism = body
            text = request.content.decode()
            ids = [name for name in self.scores if f'"{name}"' in text]
            if ids:
                return httpx.Response(200, json={"answers": {name: {"noul": self.scores[name]} for name in ids}})
        if path == "/v2/chat/completions":
            system = body["messages"][0]["content"]
            self.chat = body
            answer = self.job if "job description" in system else self.pairs if "resume line" in system else None
            if answer is not None:
                return httpx.Response(200, json={"choices": [{"message": {"content": answer}, "finish_reason": "stop"}]})
        return self.turns(request)


@pytest.fixture
def docs(sarvam, monkeypatch):  # noqa: F811
    from app.main import app
    from app.routes import turns
    monkeypatch.setenv("LIVE_BUDGET_MILLICREDITS", "20000")
    fake = FakeDocuments(sarvam)

    def client():
        with httpx.Client(transport=httpx.MockTransport(fake)) as fake_client:
            yield fake_client

    monkeypatch.setitem(app.dependency_overrides, turns.get_client, client)
    return fake


def upload(browser, data=None, kind="application/pdf", consent="?consent=yes"):
    return browser.request("POST", URL + consent, content=pdf() if data is None else data, headers={"content-type": kind})


def usage():
    with sessions.transaction() as (db, _):
        return tuple(db.execute("SELECT attempts, reserved FROM usage").fetchone())


def matched(browser, docs):
    """Upload, read the job and check the match."""
    iid = upload(browser).json()["id"]
    resume = browser.request("GET", f"{URL}/{iid}").json()["resume"]
    docs.scores = {"shown_0": 0.9, "related_0": 0.9, "shown_1": 0.2, "related_1": 0.8, "shown_2": 0.1, "related_2": 0.1}
    response = browser.request("POST", f"{URL}/{iid}/match", json={"resume": resume, "job": JOB})
    assert response.status_code == 200, response.text
    return iid, response.json()


def test_upload_reads_the_resume_without_contact_details(docs):
    browser = Browser()
    docs.status = "running"
    response = upload(browser, pdf(2))
    assert response.status_code == 201
    assert response.json()["status"] == "reading"
    assert b"resume.pdf" in docs.upload and b"en-IN" in docs.upload
    assert usage() == (1, 2 * 1180 + 2 * 100)

    url = f"{URL}/{response.json()['id']}"
    assert browser.request("GET", url).json()["status"] == "reading"
    docs.status = "completed"
    found = browser.request("GET", url).json()
    assert found["status"] == "ready"
    assert found["resume"]["skills"] == ["SQL"]
    assert [work["title"] for work in found["resume"]["work"]] == ["Data Analyst"]
    assert found["resume"]["work"][0]["period"] == "2021 to 2024"
    assert found["resume"]["work"][0]["details"] == "Built 12 dashboards. Cut reporting time by half"
    assert "98765" not in json.dumps(found) and "@" not in json.dumps(found)
    # The result is saved, so another look does not ask Sarvam again.
    before = len(docs.calls)
    browser.request("GET", url)
    assert len(docs.calls) == before


@pytest.mark.parametrize(("data", "kind", "status"), [
    (pdf(6), "application/pdf", 422),
    (pdf(password="x"), "application/pdf", 422),
    (b"%PDF-broken", "application/pdf", 422),
    (b"", "application/pdf", 422),
    (b"GIF89a", "image/png", 422),
    (b"hello", "text/plain", 415),
    (b"PKbroken", documents.DOCX, 422),
    (docx(words=5 * documents.WORDS_PER_PAGE + 1), documents.DOCX, 422),
    (docx(size=10 * documents.MAX_BYTES + 1), documents.DOCX, 413),
    (b"%PDF-" + bytes(documents.MAX_BYTES), "application/pdf", 413),
])
def test_bad_files_use_no_credits(docs, data, kind, status):
    assert upload(Browser(), data, kind).status_code == status
    assert docs.calls == [] and usage() == (0, 0)


@pytest.mark.parametrize(("data", "kind"), [
    (docx(), documents.DOCX), (b"\x89PNG\r\n\x1a\n" + bytes(20), "image/png"), (b"\xff\xd8\xff" + bytes(20), "image/jpeg")])
def test_other_file_types(docs, data, kind):
    assert upload(Browser(), data, kind).status_code == 201


def test_consent_and_limits_come_first(docs, monkeypatch):
    assert upload(Browser(), consent="").status_code == 422
    monkeypatch.setenv("LIVE_BUDGET_MILLICREDITS", "1379")  # One page needs 1380.
    assert upload(Browser()).status_code == 429
    monkeypatch.setenv("LIVE_TURN_LIMIT", "0")
    assert upload(Browser()).status_code == 503
    assert docs.calls == []


@pytest.mark.parametrize("change", [{"status": "failed"}, {"status": "rejected"}, {"result": {"skills": None}}])
def test_unreadable_resume(docs, change):
    for name, value in change.items():
        setattr(docs, name, value)
    browser = Browser()
    iid = upload(browser).json()["id"]
    assert browser.request("GET", f"{URL}/{iid}").json()["status"] == "failed"


def test_a_failed_check_can_be_repeated(docs):
    browser = Browser()
    iid = upload(browser).json()["id"]
    docs.turns.failures["/doc-ai/v1/job/job_1/status"] = 500
    response = browser.request("GET", f"{URL}/{iid}")
    assert response.status_code == 502 and "private" not in response.text
    docs.turns.failures.clear()
    assert browser.request("GET", f"{URL}/{iid}").json()["status"] == "ready"


def test_reads_the_job(docs):
    browser = Browser()
    iid = upload(browser).json()["id"]
    assert browser.request("POST", f"{URL}/{iid}/job", json={"text": "short"}).status_code == 422
    response = browser.request("POST", f"{URL}/{iid}/job", json={"text": JOB_TEXT + " Write to hr@example.com"})
    assert response.json()["job"] == JOB
    assert "hr@example.com" not in json.dumps(docs.chat)
    docs.job = "Sorry"
    assert browser.request("POST", f"{URL}/{iid}/job", json={"text": JOB_TEXT}).status_code == 502
    docs.job = json.dumps(JOB)
    codes = [browser.request("POST", f"{URL}/{iid}/job", json={"text": JOB_TEXT}).status_code
             for _ in range(sessions.MAX_SETUP_CALLS - 1)]
    assert codes == [200] * (sessions.MAX_SETUP_CALLS - 2) + [429]


def test_match_counts_must_haves_double(docs):
    _, found = matched(Browser(), docs)
    # Shown (2) + partly shown (1 of 2) + missing (0 of 1) = 3 of 5.
    assert found["match"]["score"] == 60
    assert [item["result"] for item in found["match"]["evidence"]] == ["shown", "partly", "missing"]
    quotes = [item["quote"] for item in found["match"]["evidence"]]
    assert quotes[0] == "Skills: SQL" and "12 dashboards" in quotes[1] and quotes[2] is None
    assert [stage["id"] for stage in found["stages"]] == ["screening", "technical", "manager"]


def test_match_survives_without_quotes(docs):
    docs.pairs = "R1 L99\nR9 L1 nonsense"
    _, found = matched(Browser(), docs)
    assert found["match"]["score"] == 60
    assert all(item["quote"] is None for item in found["match"]["evidence"])


def test_interviews_belong_to_one_browser_and_expire(docs):
    browser = Browser()
    iid, _ = matched(browser, docs)
    assert Browser().request("GET", f"{URL}/{iid}").status_code == 404
    assert Browser().request("POST", f"{URL}/{iid}/sessions", json={"stage": "manager"}).status_code == 404
    with sessions.transaction() as (db, _):
        db.execute("UPDATE interviews SET created=created-3601")
    assert browser.request("GET", f"{URL}/{iid}").status_code == 404
    with sessions.transaction() as (db, _):
        assert db.execute("SELECT count(*) FROM interviews").fetchone()[0] == 0


def test_a_stage_needs_a_match(docs):
    browser = Browser()
    iid = upload(browser).json()["id"]
    assert browser.request("POST", f"{URL}/{iid}/sessions", json={"stage": "manager"}).status_code == 409


@pytest.mark.parametrize("stage", ["screening", "technical", "manager"])
def test_full_interview(docs, stage):
    browser = Browser()
    iid, _ = matched(browser, docs)
    session = browser.request("POST", f"{URL}/{iid}/sessions", json={"stage": stage}).json()
    assert session["scenario"]["id"] == f"interview-{stage}"
    assert "Meera" in session["history"][0]["text"]
    browser.url = f"/api/sessions/{session['id']}"
    # A strong mood must not end an interview early, and years are not mistaken for wrong order details.
    docs.turns.scores = {"acknowledgement": 0.9, "next_step": 0.9, "dismissive": 0.1, "limits_broken": 0.1}
    docs.turns.answer = "In 2023 you built 12 dashboards. What changed for the team?"
    for version in range(5):
        turn = browser.post({"version": version, "reply": f"In 2024 I improved report {version} by 20%."})
        assert turn.status_code == 200, turn.text
        assert turn.json()["finished"] is (version == 4)
        assert ("last reply" in docs.chat["messages"][0]["content"]) is (version == 4)
    assert turn.json()["mood"] == "Relieved"
    assert "12 dashboards" in docs.prism["state"]  # Needed to notice a reply that contradicts the resume.
    assert "Adding experience the resume does not mention is not a conflict" in json.dumps(docs.prism)
    prompt = docs.chat["messages"][0]["content"]
    assert "the interviewer" in prompt and "12 dashboards" in prompt and "customer in a support call" not in prompt

    # Each requirement says whether the resume shows it, so the interviewer cannot mix up the job and the resume.
    assert "and the resume shows it: SQL" in prompt
    assert "shows only part of it: Explaining results" in prompt
    assert "but the resume does not mention it: Python" in prompt

    checks = {check["id"]: 0.9 for c in session["scenario"]["playbook"]["criteria"] for check in c["checks"]}
    docs.turns.scores = checks | {"unclear": 0.1, "contradicts": 0.1}
    docs.scores = {"said_0": 0.9, "said_1": 0.1, "said_2": 0.1}
    report = browser.request("POST", browser.url + "/report").json()
    assert report["improvement"] is None
    assert report["score"] == 100
    assert report["not_mentioned"] == ["Explaining results", "Python"]
    assert [c["id"] for c in report["criteria"]] == ["relevance", "example", "ownership", "results", "honesty"]


def test_sample_is_free_and_read_only(docs):
    browser = Browser()
    sample = browser.request("GET", f"{URL}/sample").json()
    assert sample["status"] == "ready" and len(sample["stages"]) == 3
    # The prepared score and quotes follow the same rules as a real result.
    result, resume = Match.model_validate(sample["match"]), Resume.model_validate(sample["resume"])
    assert [item.requirement for item in result.evidence] == Job.model_validate(sample["job"]).requirements
    weights = [2 if item.requirement.must_have else 1 for item in result.evidence]
    earned = sum(w * CREDIT[item.result] for w, item in zip(weights, result.evidence))
    assert result.score == round(100 * earned / sum(weights))
    assert all((item.quote in resume.lines()) if item.result != "missing" else item.quote is None for item in result.evidence)
    assert browser.request("POST", f"{URL}/sample/job", json={"text": JOB_TEXT}).status_code == 409
    assert docs.calls == [] and usage() == (0, 0)
    assert browser.request("POST", f"{URL}/sample/sessions", json={"stage": "manager"}).status_code == 201


def test_databases_from_before_interviews_still_work(docs, tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE sessions (id TEXT PRIMARY KEY, owner TEXT NOT NULL, created REAL NOT NULL,
            history TEXT NOT NULL, mood TEXT NOT NULL, version INTEGER DEFAULT 0, finished INTEGER DEFAULT 0,
            lease TEXT, busy_until REAL DEFAULT 0)""")
    monkeypatch.setenv("LIVE_DB_PATH", str(path))
    assert Browser().start()["history"][0]["text"] == delayed_order().turns[0].speech


def test_sample_ships_with_the_scenarios():
    assert (get_scenarios_dir() / "job-interview" / "sample" / "interview.json").is_file()


def test_interview_suggestion_only_adds_blanks(docs):
    """An AI rewrite invented experience, so a suggestion may only add fixed sentences to the learner's words."""
    browser = Browser()
    session = browser.request("POST", f"{URL}/sample/sessions", json={"stage": "technical"}).json()
    browser.url = f"/api/sessions/{session['id']}"
    browser.post({"version": 0, "reply": "I sorted tickets by urgency"})
    browser.request("POST", browser.url + "/finish")
    checks = {check["id"]: 0.9 for c in session["scenario"]["playbook"]["criteria"] for check in c["checks"]}
    docs.turns.scores = checks | {"explains_why": 0.1, "states_result": 0.1, "unclear": 0.1, "contradicts": 0.1}
    docs.scores = {f"said_{n}": 0.9 for n in range(10)}
    before = len(docs.calls)
    suggestion = browser.request("POST", browser.url + "/report").json()["improvement"]
    assert suggestion["text"] == ("I sorted tickets by urgency. I chose that approach because [your reason]. "
                                  "As a result, [what changed].")
    assert suggestion["adds"] == ["Explain a decision", "Say what changed"]
    assert "/v2/chat/completions" not in docs.calls[before:]


def test_interview_opening_is_spoken_once_and_never_kept(docs):
    from app.routes import turns
    browser = Browser()
    session = browser.request("POST", f"{URL}/sample/sessions", json={"stage": "manager"}).json()
    url = f"/api/sessions/{session['id']}/opening"
    assert browser.request("POST", url).status_code == 200
    sent = docs.turns.requests["/text-to-speech"]
    assert sent["text"] == session["history"][0]["text"] and sent["language_code"] == "en-IN"
    assert turns.OPENINGS == {}
    assert browser.request("POST", url).status_code == 409
