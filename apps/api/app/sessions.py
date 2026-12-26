"""Single-host session storage. No database transaction spans a provider call."""
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

MAX_REPLIES = 6
HOUR = 3600
LEASE_SECONDS = 120
DEFAULT_DB = Path(__file__).resolve().parents[3] / "private" / "live.sqlite3"


def positive(name: str, default: int = 0) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return 0
    return value if 0 < value <= 10**12 else 0


@dataclass(frozen=True)
class Limits:
    turns: int
    budget: int
    reserve: int
    hourly: int
    peer_hourly: int

    @classmethod
    def configured(cls):
        return cls(positive("LIVE_TURN_LIMIT"), positive("LIVE_BUDGET_MILLICREDITS"),
                   positive("LIVE_TURN_MILLICREDITS"), positive("LIVE_CLIENT_HOURLY", 12),
                   positive("LIVE_PEER_HOURLY", 60))

    @property
    def enabled(self):
        return min(self.turns, self.budget, self.reserve, self.hourly, self.peer_hourly) > 0


@dataclass(frozen=True)
class Client:
    owner: str
    peer: str


_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, created REAL NOT NULL,
    history TEXT NOT NULL, mood TEXT NOT NULL, version INTEGER DEFAULT 0,
    finished INTEGER DEFAULT 0, lease TEXT, busy_until REAL DEFAULT 0,
    scenario TEXT, opened INTEGER DEFAULT 0, quick INTEGER DEFAULT 0, moments TEXT DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS interviews (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, created REAL NOT NULL,
    calls INTEGER DEFAULT 0, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY CHECK (id=1), attempts INTEGER, reserved INTEGER
);
INSERT OR IGNORE INTO usage VALUES (1, 0, 0);
CREATE TABLE IF NOT EXISTS events (
    at REAL NOT NULL, owner TEXT NOT NULL, peer TEXT NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS votes (
    owner TEXT NOT NULL, pair TEXT NOT NULL, choice TEXT NOT NULL, PRIMARY KEY (owner, pair)
);
CREATE TABLE IF NOT EXISTS reports (session TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS expiry ON events(at);
"""


@contextmanager
def transaction():
    path = Path(os.getenv("LIVE_DB_PATH", str(DEFAULT_DB)))
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            db.executescript(_SCHEMA)
            # Older databases lack these columns.
            columns = {row["name"] for row in db.execute("PRAGMA table_info(sessions)")}
            for name, kind in (("scenario", "TEXT"), ("opened", "INTEGER DEFAULT 0"), ("quick", "INTEGER DEFAULT 0"),
                               ("moments", "TEXT DEFAULT '[]'")):
                if name not in columns:
                    db.execute(f"ALTER TABLE sessions ADD COLUMN {name} {kind}")
            # Expiry must commit even when a subsequent read returns 404.
            with db:
                now = time.time()
                db.execute("DELETE FROM events WHERE at <= ?", (now - HOUR,))
                db.execute("DELETE FROM sessions WHERE created <= ? AND busy_until <= ?",
                           (now - HOUR, now))
                db.execute("DELETE FROM interviews WHERE created <= ?", (now - HOUR,))
                db.execute("DELETE FROM reports WHERE session NOT IN (SELECT id FROM sessions)")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db, time.time()
    except (sqlite3.Error, OSError) as exc:
        raise HTTPException(503, "Session storage unavailable.") from exc


def blocked(db, client: Client, limits: Limits, kind="turn") -> bool:
    usage = db.execute("SELECT * FROM usage").fetchone()
    if usage["attempts"] >= limits.turns or usage["reserved"] + limits.reserve > limits.budget:
        return True
    counts = db.execute(
        "SELECT total(owner=?), total(peer=?) FROM events WHERE kind=?",
        (client.owner, client.peer, kind),
    ).fetchone()
    # Allow a few abandoned starts without consuming billable capacity.
    factor = 2 if kind == "start" else 1
    return counts[0] >= factor * limits.hourly or counts[1] >= factor * limits.peer_hourly


def start(client: Client, limits: Limits, opening, scenario=None, quick=False):
    """`scenario` holds a personal interview as JSON. Without it, the session uses the delayed order.

    `quick` marks the Quick-Test, which may use a different voice.
    """
    with transaction() as (db, now):
        if blocked(db, client, limits) or blocked(db, client, limits, "start"):
            raise HTTPException(429, "Live usage limit reached. Use the scripted preview.")
        sid = str(uuid4())
        history = [{"speaker": "customer", "text": opening.speech}]
        db.execute("INSERT INTO sessions(id,owner,created,history,mood,scenario,quick) VALUES (?,?,?,?,?,?,?)",
                   (sid, client.owner, now, json.dumps(history), opening.mood, scenario, quick))
        db.execute("INSERT INTO events VALUES (?,?,?,'start')", (now, client.owner, client.peer))
        return read(db, sid, client)


def read(db, sid: str, client: Client):
    row = db.execute("SELECT * FROM sessions WHERE id=? AND owner=?", (sid, client.owner)).fetchone()
    if not row:
        raise HTTPException(404, "Session not found or expired.")
    return dict(id=sid, history=json.loads(row["history"]), mood=row["mood"],
                version=row["version"], finished=bool(row["finished"]), quick=bool(row["quick"]),
                moments=json.loads(row["moments"]),
                scenario=json.loads(row["scenario"]) if row["scenario"] else None)


def reserve(sid: str, version: int, client: Client, limits: Limits):
    with transaction() as (db, now):
        session = read(db, sid, client)
        if session["finished"] or session["version"] != version or version >= MAX_REPLIES:
            raise HTTPException(409, "This session has ended or advanced.")
        return session, _lease(db, now, sid, client, limits)


def reserve_report(sid: str, client: Client, limits: Limits):
    """Return the finished session, its saved report if any, and a lease if a report is needed."""
    with transaction() as (db, now):
        session = read(db, sid, client)
        if not session["finished"] or not session["version"]:
            raise HTTPException(409, "Finish a conversation with at least one reply first.")
        saved = db.execute("SELECT body FROM reports WHERE session=?", (sid,)).fetchone()
        if saved:
            return session, json.loads(saved["body"]), None
        return session, None, _lease(db, now, sid, client, limits)


def _lease(db, now: float, sid: str, client: Client, limits: Limits) -> str:
    """Hold the session for one billable attempt and count it against every limit."""
    lease = str(uuid4())
    changed = db.execute(
        "UPDATE sessions SET lease=?, busy_until=? WHERE id=? AND busy_until<=?",
        (lease, now + LEASE_SECONDS, sid, now),
    )
    if not changed.rowcount:
        raise HTTPException(409, "This session is already being processed.")
    if blocked(db, client, limits):
        raise HTTPException(429, "Live usage limit reached. Use the scripted preview.")
    db.execute("UPDATE usage SET attempts=attempts+1, reserved=reserved+?", (limits.reserve,))
    db.execute("INSERT INTO events VALUES (?,?,?,'turn')", (now, client.owner, client.peer))
    return lease


def reserve_opening(sid: str, client: Client, limits: Limits) -> None:
    """Allow one paid opening per session. It uses budget, but not one of the learner's attempts."""
    with transaction() as (db, _):
        read(db, sid, client)
        if db.execute("SELECT reserved FROM usage").fetchone()[0] + limits.reserve > limits.budget:
            raise HTTPException(429, "Live usage limit reached.")
        if not db.execute("UPDATE sessions SET opened=1 WHERE id=? AND opened=0 AND version=0 AND finished=0", (sid,)).rowcount:
            raise HTTPException(409, "The opening has already been spoken.")
        db.execute("UPDATE usage SET reserved=reserved+?", (limits.reserve,))


def release(sid: str, lease: str, completed=None, report=None):
    """Keep the reservation on failure. A stale worker cannot overwrite a newer turn."""
    with transaction() as (db, _):
        changed = db.execute("UPDATE sessions SET busy_until=0, lease=NULL WHERE id=? AND lease=?",
                             (sid, lease))
        if not changed.rowcount:
            raise HTTPException(409, "Turn lease expired.")
        if completed is not None:
            db.execute("""UPDATE sessions SET history=?, mood=?, version=version+1, finished=?, moments=?
                          WHERE id=?""", (json.dumps(completed["history"]), completed["mood"],
                                         completed["finished"], json.dumps(completed["moments"]), sid))
        if report is not None:
            db.execute("INSERT OR REPLACE INTO reports VALUES (?,?)", (sid, json.dumps(report)))


def finish(sid: str, client: Client):
    with transaction() as (db, now):
        read(db, sid, client)
        changed = db.execute("UPDATE sessions SET finished=1, lease=NULL WHERE id=? AND busy_until<=?",
                             (sid, now))
        if not changed.rowcount:
            raise HTTPException(409, "A reply is already being processed.")
        return read(db, sid, client)


MAX_SETUP_CALLS = 6  # Billable steps after the upload, such as reading the job again.


def start_interview(client: Client, limits: Limits, body: dict) -> str:
    """Store a new interview and count its upload as one live attempt."""
    with transaction() as (db, now):
        if blocked(db, client, limits):
            raise HTTPException(429, "Live usage limit reached. Try the sample resume.")
        db.execute("UPDATE usage SET attempts=attempts+1, reserved=reserved+?", (limits.reserve,))
        db.execute("INSERT INTO events VALUES (?,?,?,'turn')", (now, client.owner, client.peer))
        iid = str(uuid4())
        db.execute("INSERT INTO interviews(id,owner,created,body) VALUES (?,?,?,?)",
                   (iid, client.owner, now, json.dumps(body)))
        return iid


def _interview(db, iid: str, client: Client):
    row = db.execute("SELECT * FROM interviews WHERE id=? AND owner=?", (iid, client.owner)).fetchone()
    if not row:
        raise HTTPException(404, "This interview has expired. Upload the resume again.")
    return row


def read_interview(iid: str, client: Client) -> dict:
    with transaction() as (db, _):
        return json.loads(_interview(db, iid, client)["body"])


def spend_setup_call(iid: str, client: Client) -> None:
    """The upload already reserved credits for these calls, so cap how often they run."""
    with transaction() as (db, _):
        row = _interview(db, iid, client)
        if row["calls"] >= MAX_SETUP_CALLS:
            raise HTTPException(429, "Too many changes to this interview. Upload the resume again.")
        db.execute("UPDATE interviews SET calls=calls+1 WHERE id=?", (iid,))


def update_interview(iid: str, client: Client, **changes) -> dict:
    with transaction() as (db, _):
        body = json.loads(_interview(db, iid, client)["body"]) | changes
        db.execute("UPDATE interviews SET body=? WHERE id=?", (json.dumps(body), iid))
        return body
