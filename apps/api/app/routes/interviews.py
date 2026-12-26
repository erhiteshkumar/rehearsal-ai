"""Set up a practice interview: upload a resume, add a job, see the match, then choose a stage."""
import json
import logging
from dataclasses import replace
from typing import Annotated, Literal

import httpx
from contracts.interview import Job, Match, Resume, Stage
from evaluation_engine.resume import INSTRUCTIONS, SCHEMA, match, read_job, read_resume
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sarvam_adapters.documents import UnreadableDocument, fetch_extraction, start_extraction
from sarvam_adapters.translate import SarvamError
from scenario_engine.interview import StageOption, build_interview, stages

from app import sessions
from app.documents import NAMES, uploaded_resume
from app.routes.scenarios import get_scenarios_dir
from app.routes.turns import Owner, Session, api_key, enabled_limits, get_client

router = APIRouter(prefix="/interviews")
logger = logging.getLogger(__name__)
SAMPLE = "sample"  # A prepared example. It is read-only and uses no credits until a conversation starts.
PAGE_MILLICREDITS = 1180  # Rs 1 a page plus 18% GST.
Http = Annotated[httpx.Client, Depends(get_client)]


class JobText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=40, max_length=6000)]


class Details(BaseModel):
    """What the learner confirmed after checking what was read."""

    model_config = ConfigDict(extra="forbid")
    resume: Resume
    job: Job


class StageChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Stage


class Interview(BaseModel):
    id: str
    status: Literal["reading", "ready", "failed"]
    resume: Resume | None = None
    job: Job | None = None
    match: Match | None = None
    stages: list[StageOption] = Field(default=[], description="Offered once the match is known.")


def _load(iid: str, owner: sessions.Client) -> dict:
    if iid == SAMPLE:
        path = get_scenarios_dir() / "job-interview" / "sample" / "interview.json"
        return {"status": "ready", **json.loads(path.read_text(encoding="utf-8"))}
    return sessions.read_interview(iid, owner)


def _spend(iid: str, owner: sessions.Client) -> None:
    enabled_limits()
    if iid == SAMPLE:
        raise HTTPException(409, "The sample cannot be changed. Upload a resume instead.")
    sessions.spend_setup_call(iid, owner)


def _show(iid: str, body: dict) -> Interview:
    shown = Interview(id=iid, **{name: body.get(name) for name in ("status", "resume", "job", "match")})
    if shown.resume and shown.job and shown.match:
        shown.stages = stages(shown.resume, shown.job, shown.match)
    return shown


@router.post("", status_code=201)
def upload_resume(consent: Annotated[Literal["yes"], Query(description="The learner agreed to send the file to Sarvam.")],
                  file: Annotated[tuple[bytes, str, int], Depends(uploaded_resume)], owner: Owner, client: Http) -> Interview:
    """Send the file to Document AI. It counts as one live attempt and the file is not kept here."""
    data, kind, pages = file
    limits = enabled_limits()
    # Reserve for the pages, and for the calls that read the job and check the match.
    budget = replace(limits, reserve=pages * PAGE_MILLICREDITS + 2 * limits.reserve)
    iid = sessions.start_interview(owner, budget, {"status": "failed"})
    try:
        document = start_extraction(data, NAMES[kind], kind, SCHEMA, INSTRUCTIONS, api_key(), client=client)
    except SarvamError as error:
        logger.warning("Resume upload failed: %s", error)
        raise HTTPException(502, "The resume could not be sent. Try again.") from None
    return _show(iid, sessions.update_interview(iid, owner, status="reading", document=document))


@router.get("/{iid}")
def get_interview(iid: str, owner: Owner, client: Http) -> Interview:
    """Also collects the resume once Document AI has finished."""
    body = _load(iid, owner)
    if body["status"] == "reading":
        try:
            found = fetch_extraction(body["document"], api_key(), client=client)
            if found is not None:
                resume = read_resume(found).model_dump()
                body = sessions.update_interview(iid, owner, status="ready", resume=resume)
        except UnreadableDocument as error:
            logger.warning("Resume not readable: %s", error)
            body = sessions.update_interview(iid, owner, status="failed")
        except SarvamError as error:
            logger.warning("Resume check failed: %s", error)
            raise HTTPException(502, "The resume could not be checked. Try again.") from None
    return _show(iid, body)


@router.post("/{iid}/job")
def add_job(iid: str, body: JobText, owner: Owner, client: Http) -> Interview:
    """List the requirements in a pasted job description."""
    _spend(iid, owner)
    try:
        job = read_job(body.text, api_key(), client=client)
    except SarvamError as error:
        logger.warning("Job not read: %s", error)
        raise HTTPException(502, "The job requirements could not be read. Try again.") from None
    return _show(iid, sessions.update_interview(iid, owner, job=job.model_dump(), match=None))


@router.post("/{iid}/match")
def check_match(iid: str, body: Details, owner: Owner, client: Http) -> Interview:
    """Compare the details the learner confirmed."""
    _spend(iid, owner)
    try:
        result = match(body.resume, body.job, api_key(), client=client)
    except SarvamError as error:
        logger.warning("Match failed: %s", error)
        raise HTTPException(502, "The match could not be checked. Try again.") from None
    return _show(iid, sessions.update_interview(iid, owner, **body.model_dump(), match=result.model_dump()))


@router.post("/{iid}/sessions", status_code=201)
def start_interview(iid: str, body: StageChoice, owner: Owner) -> Session:
    limits = enabled_limits()
    ready = _show(iid, _load(iid, owner))
    if not (ready.resume and ready.job and ready.match):
        raise HTTPException(409, "Check your match first.")
    scenario = build_interview(body.stage, ready.resume, ready.job, ready.match)
    return Session(**sessions.start(owner, limits, scenario.turns[0], scenario.model_dump_json()))
