"""Blind voice comparison using saved clips. Nothing here calls Sarvam."""
import hashlib
import os
from pathlib import Path
from typing import Literal

from contracts.scenario import Mood
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, ValidationError

from app import sessions
from app.routes.turns import COOKIE, Owner

router = APIRouter(prefix="/voicelab")
DEFAULT_DIR = Path(__file__).resolve().parents[4] / "benchmarks/cache/voicelab"
HINDI = "hi-IN"
# In menu order. Hindi keeps the first file name, and every other language has its own report.
REPORTS = {HINDI: "report.json"} | {
    code: f"report-{code}.json" for code in ("en-IN", "ta-IN", "te-IN", "bn-IN", "gu-IN", "kn-IN", "pa-IN")}
VOTES_PER_HOUR = 600  # For one API peer.

Label = Literal["Flash", "Beta"]
Side = Literal["a", "b"]
Choice = Label | Literal["Tie", "Neither"]  # Neither voice had the intended mood.


class Strict(BaseModel):
    # Refuse unexpected fields, so private data in a report can never reach the page.
    model_config = ConfigDict(extra="forbid")


class Voice(Strict):
    label: Label
    attempts: int
    clips: int
    details_kept: int
    details: int
    word_error: float
    character_error: float
    median_ms: int
    slowest_ms: int


class Result(Strict):
    transcript: str
    changed: list[str]


class Case(Strict):
    id: str
    intent: Mood
    text: str
    details: list[str]
    results: dict[Label, Result]


class Round(Strict):
    id: Literal["plain", "mood"]
    made: str
    voices: list[Voice]
    cases: list[Case]


class Report(Strict):
    language: str
    rounds: list[Round]


class Ballot(BaseModel):
    choice: Side | Literal["tie", "neither"]
    # Which voice was which. Empty until the mood round is finished.
    a: Label | None = None
    b: Label | None = None


class Pair(BaseModel):
    id: str
    round: Literal["plain", "mood"]
    intent: Mood
    text: str
    vote: Ballot | None


class RoundResults(Round):
    votes: dict[Choice, int] | None  # A changing total would give the voice away.


class VoiceLab(BaseModel):
    language: str
    languages: list[str]  # Those with recordings.
    votes_until_reveal: int
    rounds: list[RoundResults]
    pairs: list[Pair]


class Vote(Strict):
    pair: str
    choice: Side | Literal["tie", "neither"]


def folder() -> Path:
    return Path(os.getenv("VOICELAB_DIR") or DEFAULT_DIR)


def load() -> dict[str, Report]:
    """The report for each recorded language."""
    found = {}
    for language, name in REPORTS.items():
        try:
            found[language] = Report.model_validate_json((folder() / name).read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValidationError):
            raise HTTPException(500, "The VoiceLab report is invalid.") from None
    return found


def _clip(case: str, label: Label) -> Path:
    return folder() / "clips" / f"{case}-{label.lower()}.wav"


def _pairs(report: Report) -> dict[str, tuple[Round, Case]]:
    return {case.id: (found, case) for found in report.rounds for case in found.cases
            if all(_clip(case.id, label).is_file() for label in ("Flash", "Beta"))}


def _find(pair: str) -> tuple[str, Round] | None:
    """The language and round of a pair. IDs are unique across languages."""
    return next(((language, pairs[pair][0]) for language, report in load().items()
                 if pair in (pairs := _pairs(report))), None)


def _sides(owner: str, pair: str) -> dict[Side, Label]:
    """A fixed random order for each browser, so nobody can learn it from someone else."""
    swap = hashlib.sha256(f"{owner}:{pair}".encode()).digest()[0] % 2
    return {"a": "Beta", "b": "Flash"} if swap else {"a": "Flash", "b": "Beta"}


def returning(request: Request) -> None:
    """The order depends on the cookie, so a clip or vote without one would not match the page."""
    if not request.cookies.get(COOKIE):
        raise HTTPException(400, "Allow cookies, then reload the page.")


def _votes(found: Round, counts: list[tuple[str, Choice, int]]) -> dict[Choice, int]:
    votes = {"Flash": 0, "Beta": 0, "Tie": 0} | ({"Neither": 0} if found.id == "mood" else {})
    ids = {case.id for case in found.cases}
    for pair, choice, count in counts:
        if pair in ids:
            votes[choice] += count
    return votes


@router.get("")
def voicelab(owner: Owner, language: str = HINDI) -> VoiceLab:
    """Hide a language's names and totals until this browser finishes its mood round, so every vote there is blind."""
    reports = {code: report for code, report in load().items() if _pairs(report)}
    if language not in reports:
        language = next(iter(reports), HINDI)
    report = reports.get(language)
    pairs = _pairs(report) if report else {}
    with sessions.transaction() as (db, _):
        mine = dict(db.execute("SELECT pair, choice FROM votes WHERE owner=?", (owner.owner,)).fetchall())
        counts = db.execute("SELECT pair, choice, count(*) FROM votes GROUP BY pair, choice").fetchall()
    left = sum(found.id == "mood" and case.id not in mine for found, case in pairs.values())

    def ballot(pair: str) -> Ballot | None:
        if pair not in mine:
            return None
        sides = _sides(owner.owner, pair)
        choice = next((side for side, label in sides.items() if label == mine[pair]), mine[pair].lower())
        return Ballot(choice=choice, **({} if left else sides))

    return VoiceLab(
        language=language, languages=list(reports),
        votes_until_reveal=left,
        rounds=[RoundResults(**found.model_dump(), votes=None if left else _votes(found, counts))
                for found in report.rounds] if report else [],
        pairs=[Pair(id=case.id, round=found.id, intent=case.intent, text=case.text, vote=ballot(case.id))
               # The mood round matters most, so show it before people stop.
               for found, case in sorted(pairs.values(), key=lambda item: item[0].id != "mood")],
    )


@router.get("/clips/{pair}/{side}", dependencies=[Depends(returning)])
def clip(pair: str, side: Side, owner: Owner) -> Response:
    if not _find(pair):
        raise HTTPException(404, "Clip not found.")
    # Send only the bytes: no file name, size or date that could give the voice away.
    return Response(_clip(pair, _sides(owner.owner, pair)[side]).read_bytes(), media_type="audio/wav",
                    headers={"Cache-Control": "private, no-store"})


@router.post("/votes", dependencies=[Depends(returning)])
def vote(body: Vote, owner: Owner) -> VoiceLab:
    """Record one vote per browser and pair, then return the updated page."""
    found = _find(body.pair)
    if not found:
        raise HTTPException(404, "Pair not found.")
    language, round_ = found
    if body.choice == "neither" and round_.id != "mood":
        raise HTTPException(422, "That answer is only for the mood round.")
    sides = _sides(owner.owner, body.pair)
    choice = sides[body.choice] if body.choice in sides else body.choice.capitalize()
    with sessions.transaction() as (db, now):
        recent = db.execute("SELECT count(*) FROM events WHERE kind='vote' AND peer=?", (owner.peer,)).fetchone()[0]
        if recent >= VOTES_PER_HOUR:
            raise HTTPException(429, "Too many votes right now. Try again later.")
        added = db.execute("INSERT OR IGNORE INTO votes VALUES (?,?,?)", (owner.owner, body.pair, choice))
        if added.rowcount:
            db.execute("INSERT INTO events VALUES (?,?,?,'vote')", (now, owner.owner, owner.peer))
    return voicelab(owner, language)
