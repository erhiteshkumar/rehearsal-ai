import base64
import hashlib
import logging
import os
import secrets
from collections.abc import Iterator
from typing import Annotated, Literal
from uuid import UUID

import httpx
from contracts.scenario import Mood
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sarvam_adapters.translate import SarvamError
from voice_engine import Line, run_turn

from app import sessions
from app.routes.scenarios import delayed_order

router = APIRouter()
logger = logging.getLogger(__name__)
SPEAKER = "shubh_hi_customer"
COOKIE = "rehearsal_client"


class TurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=0)
    reply: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Speech(BaseModel):
    audio_base64: str
    media_type: Literal["audio/wav"] = "audio/wav"
    model: str
    is_fallback: bool


class Session(BaseModel):
    id: str
    history: list[Line]
    mood: Mood
    version: int
    finished: bool


class TurnResponse(Session):
    text: str
    previous_mood: Mood
    reason: str
    probabilities: dict[str, float]
    speech: Speech | None
    timings_ms: dict[str, int]


def get_client() -> Iterator[httpx.Client]:
    with httpx.Client() as client:
        yield client


def identify(request: Request, response: Response) -> sessions.Client:
    response.headers["Cache-Control"] = "private, no-store"
    token = request.cookies.get(COOKIE)
    if not token or len(token) != 43:
        token = secrets.token_urlsafe(32)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https" or os.getenv("LIVE_SECURE_COOKIE") == "1",
                            path="/api", max_age=86400)
    peer = request.client.host if request.client else "unknown"
    return sessions.Client(hashlib.sha256(token.encode()).hexdigest(),
                           hashlib.sha256(peer.encode()).hexdigest())


Owner = Annotated[sessions.Client, Depends(identify)]


def api_key() -> str:
    return os.getenv("SARVAM_API_KEY", "").strip()


def enabled_limits() -> sessions.Limits:
    limits = sessions.Limits.configured()
    if not api_key() or not limits.enabled:
        raise HTTPException(503, "Live turns are disabled.")
    return limits


@router.get("/scenarios/delayed-order/turns")
def live_availability(owner: Owner) -> dict[str, bool]:
    limits = sessions.Limits.configured()
    if not api_key() or not limits.enabled:
        return {"available": False}
    with sessions.transaction() as (db, _):
        return {"available": not sessions.blocked(db, owner, limits)
                and not sessions.blocked(db, owner, limits, "start")}


@router.post("/sessions", status_code=201)
def start_session(owner: Owner) -> Session:
    return Session(**sessions.start(owner, enabled_limits(), delayed_order().turns[0]))


@router.get("/sessions/{sid}")
def get_session(sid: UUID, owner: Owner) -> Session:
    with sessions.transaction() as (db, _):
        return Session(**sessions.read(db, str(sid), owner))


@router.post("/sessions/{sid}/finish")
def finish_session(sid: UUID, owner: Owner) -> Session:
    return Session(**sessions.finish(str(sid), owner))


@router.post("/sessions/{sid}/turns")
def create_turn(sid: UUID, body: TurnRequest, owner: Owner,
                client: Annotated[httpx.Client, Depends(get_client)]) -> TurnResponse:
    limits = enabled_limits()
    scenario = delayed_order()
    state, lease = sessions.reserve(str(sid), body.version, owner, limits)
    completed = None
    try:
        history = [Line(**line) for line in state["history"]]
        turn = run_turn(scenario, history, body.reply, state["mood"], api_key(),
                        client=client, speaker=SPEAKER)
        if turn.speech_error:
            logger.warning("Live turn has no audio: %s", turn.speech_error)
        version = state["version"] + 1
        result = TurnResponse(
            id=str(sid), version=version, text=turn.text,
            history=[*history, Line("agent", body.reply), Line("customer", turn.text)],
            previous_mood=turn.change.previous, mood=turn.change.mood,
            reason=turn.change.reason, probabilities=turn.probabilities,
            speech=turn.clip and Speech(
                audio_base64=base64.b64encode(turn.clip.audio).decode(),
                model=turn.clip.model, is_fallback=turn.clip.is_fallback,
            ),
            timings_ms=turn.timings_ms,
            finished=turn.change.mood == "Relieved" or version >= sessions.MAX_REPLIES,
        )
        completed = result.model_dump(include={"history", "mood", "finished"})
        return result
    except SarvamError as error:
        logger.warning("Live turn failed: %s", error)
        raise HTTPException(502, "The live turn failed. Try again.") from None
    finally:
        sessions.release(str(sid), lease, completed)
