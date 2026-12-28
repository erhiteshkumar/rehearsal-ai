import base64
import hashlib
import json
import logging
import math
import os
import secrets
from collections.abc import Iterator, Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import httpx
from contracts.scenario import Mood, Scenario
from emotion_engine import THRESHOLD, MoodChange
from evaluation_engine import Moment, Report, evaluate
from evaluation_engine.resume import spoken_gaps
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter
from sarvam_adapters.speech import SpeechClip, SpeechModel, synthesize
from sarvam_adapters.translate import SarvamError
from sarvam_adapters.turn import NoSpeechError
from voice_engine import LIVE_FLASH, Line, run_turn

from app import sessions
from app.audio import recorded_wav
from app.routes.scenarios import HINDI, get_scenarios_dir, support_scenarios

router = APIRouter()
logger = logging.getLogger(__name__)
INTERVIEWER = "zarina_en_conversation"
CUSTOMERS = {HINDI: "shubh_hi_customer", "en-IN": "deven_en_conversation", "ta-IN": "arun_ta_customer",
             "te-IN": "srinath_te_customer", "bn-IN": "arnab_bn_conversation",
             "gu-IN": "bhavik_gu_conversation", "kn-IN": "darshan_kn_customer", "pa-IN": "anand_pa_customer",
             "ml-IN": "sreejith_ml_customer", "od-IN": "ashis_or_customer", "mr-IN": "nilesh_mr_conversation"}
COOKIE = "rehearsal_client"
REPORT = TypeAdapter(Report)
OPENINGS: dict[tuple[str, str], SpeechClip] = {}  # Openings that are the same for everyone, so they are paid for once.


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: str = HINDI


class TurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=0)
    reply: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Availability(BaseModel):
    available: bool
    samples: int
    languages: list[str]  # Those with every Quick-Test recording.
    retry_after: int | None = None  # Seconds until the hourly limit frees a place.
    used_up: bool = False  # The total limit is reached. It does not reset by itself.


class Speech(BaseModel):
    audio_base64: str
    media_type: Literal["audio/wav"] = "audio/wav"
    model: str
    is_fallback: bool

    @classmethod
    def of(cls, clip: SpeechClip) -> "Speech":
        return cls(audio_base64=base64.b64encode(clip.audio).decode(), model=clip.model, is_fallback=clip.is_fallback)


class Session(BaseModel):
    id: str
    history: list[Line]
    mood: Mood
    version: int
    finished: bool
    language: str = HINDI  # Used only without a scenario.
    scenario: Scenario | None = None  # Set only for a personal interview.


def session_scenario(state: dict) -> Scenario:
    return Scenario.model_validate(state["scenario"]) if state["scenario"] else support_scenarios()[state["language"]]


def session_voice(state: dict) -> tuple[str, Sequence[SpeechModel]]:
    """The speaker and models for a session.

    The support customer uses the unreleased voice if it is set up, because that voice can follow the mood.
    Its real name stays on the server. Flash backs it up with the same speaker in Hindi, and with
    a speaker of the language otherwise. Together their timeouts match Flash alone, so a turn
    stays under the web proxy's limit.
    """
    if state["scenario"]:
        return INTERVIEWER, (LIVE_FLASH,)
    beta, speaker = os.getenv("VOICELAB_BETA_MODEL"), os.getenv("VOICELAB_SPEAKER")
    if beta and speaker:
        try:
            moods = {str(mood): str(control) for mood, control in json.loads(os.getenv("VOICELAB_BETA_MOODS") or "{}").items()}
        except (ValueError, AttributeError):
            logger.warning("VOICELAB_BETA_MOODS is not valid JSON, so the customer uses Flash.")
        else:
            return speaker, (SpeechModel(beta, max_chars=500, timeout=5, mood_prefixes=moods, label="Beta"),
                             replace(LIVE_FLASH, timeout=3,
                                     speaker=None if state["language"] == HINDI else CUSTOMERS[state["language"]]))
    return CUSTOMERS[state["language"]], (LIVE_FLASH,)


def moments(scenario: Scenario, history: Sequence[Line], state: dict) -> list[Moment]:
    """What each reply did to the mood, with the learner's own words."""
    judgements = scenario.playbook.judgements
    replies = [line.text for line in history if line.speaker == "agent"]
    changes = [MoodChange(**change) for change in state["moments"]]
    return [Moment(number, text, change.previous, change.mood, change.reason,
                   [getattr(judgements, need).label for need in change.missing])
            for number, (text, change) in enumerate(zip(replies, changes), 1)]


class TurnResponse(Session):
    text: str
    previous_mood: Mood
    reason: str
    probabilities: dict[str, float]
    threshold: float = THRESHOLD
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
                            path="/api", max_age=30 * 86400)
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


def sample_clips(language: str = HINDI) -> list[Path]:
    """Recorded agent replies for the Quick-Test, one per scripted reply. All or none."""
    scenario = support_scenarios().get(language)
    if not scenario:
        return []
    folder = get_scenarios_dir() / "customer-support" / "samples"
    replies = sum(turn.reply is not None for turn in scenario.turns)
    name = "delayed-order" if language == HINDI else f"delayed-order-{language}"
    clips = [folder / f"{name}-{number}.wav" for number in range(1, replies + 1)]
    return clips if all(clip.is_file() for clip in clips) else []


@router.get("/scenarios/delayed-order/samples/{number}")
def sample_clip(number: int, language: str = HINDI) -> FileResponse:
    clips = sample_clips(language)
    if not 1 <= number <= len(clips):
        raise HTTPException(404, "Sample not found.")
    return FileResponse(clips[number - 1], media_type="audio/wav")


@router.get("/scenarios/delayed-order/turns")
def live_availability(owner: Owner) -> Availability:
    limits = sessions.Limits.configured()
    samples, languages = len(sample_clips()), [language for language in support_scenarios() if sample_clips(language)]
    if not api_key() or not limits.enabled:
        return Availability(available=False, samples=samples, languages=languages)
    with sessions.transaction() as (db, _):
        wait = sessions.wait_seconds(db, owner, limits, "turn", "start")
    return Availability(available=not wait, samples=samples, languages=languages, used_up=wait == math.inf,
                        retry_after=math.ceil(wait) if 0 < wait < math.inf else None)


@router.post("/sessions", status_code=201)
def start_session(owner: Owner, body: StartRequest | None = None) -> Session:
    language = body.language if body else HINDI
    scenario = support_scenarios().get(language)
    if not scenario or language not in CUSTOMERS:
        raise HTTPException(422, "This language is not available.")
    return Session(**sessions.start(owner, enabled_limits(), scenario.turns[0], language=language))


@router.get("/sessions/{sid}")
def get_session(sid: UUID, owner: Owner) -> Session:
    with sessions.transaction() as (db, _):
        return Session(**sessions.read(db, str(sid), owner))


@router.post("/sessions/{sid}/opening")
def speak_opening(sid: UUID, owner: Owner, client: Annotated[httpx.Client, Depends(get_client)]) -> Speech:
    """Speak the character's first line."""
    limits = enabled_limits()
    with sessions.transaction() as (db, _):
        state = sessions.read(db, str(sid), owner)
    text = state["history"][0]["text"]
    speaker, models = session_voice(state)
    clip = OPENINGS.get((text, models[0].name))
    if not clip:
        sessions.reserve_opening(str(sid), owner, limits)
        try:
            clip = synthesize(text, api_key(), client=client, speaker=speaker, mood=state["mood"], models=models,
                              language_code=session_scenario(state).language)
        except SarvamError as error:
            logger.warning("Opening has no audio: %s", error)
            raise HTTPException(502, "The opening could not be spoken.") from None
        # A personal interview's opening quotes the learner's details, so never keep it.
        if not state["scenario"] and not clip.is_fallback:
            OPENINGS[text, clip.model] = clip
    return Speech.of(clip)


@router.post("/sessions/{sid}/finish")
def finish_session(sid: UUID, owner: Owner) -> Session:
    return Session(**sessions.finish(str(sid), owner))


@router.post("/sessions/{sid}/report")
def create_report(sid: UUID, owner: Owner, client: Annotated[httpx.Client, Depends(get_client)]) -> Report:
    """Score a finished conversation. It uses one live attempt, and asking again returns the saved report."""
    state, saved, lease = sessions.reserve_report(str(sid), owner, enabled_limits())
    if saved:
        return REPORT.validate_python(saved)
    body = None
    try:
        scenario = session_scenario(state)
        history = [Line(**line) for line in state["history"]]
        report = evaluate(scenario, history, api_key(), client=client)
        if state["scenario"]:
            report = replace(report, not_mentioned=spoken_gaps(scenario, history, api_key(), client=client))
        report = replace(report, moments=moments(scenario, history, state))
        body = REPORT.dump_python(report, mode="json")
        return report
    except SarvamError as error:
        logger.warning("Coaching report failed: %s", error)
        raise HTTPException(502, "The report could not be made. Try again.") from None
    finally:
        sessions.release(str(sid), lease, report=body)


@router.post("/sessions/{sid}/turns")
def create_turn(sid: UUID, body: TurnRequest, owner: Owner,
                client: Annotated[httpx.Client, Depends(get_client)]) -> TurnResponse:
    return _take_turn(sid, body.version, body.reply, owner, client)


@router.post("/sessions/{sid}/turns/audio")
def create_spoken_turn(sid: UUID, version: Annotated[int, Query(ge=0)],
                       audio: Annotated[bytes, Depends(recorded_wav)], owner: Owner,
                       client: Annotated[httpx.Client, Depends(get_client)]) -> TurnResponse:
    """Take a turn from a WAV recording. The audio is sent to Saaras and never stored."""
    return _take_turn(sid, version, audio, owner, client)


def _take_turn(sid: UUID, version: int, reply: str | bytes, owner: sessions.Client,
               client: httpx.Client) -> TurnResponse:
    limits = enabled_limits()
    state, lease = sessions.reserve(str(sid), version, owner, limits)
    completed = None
    try:
        scenario = session_scenario(state)
        most = scenario.playbook.replies or sessions.MAX_REPLIES
        last = state["version"] + 1 >= most
        history = [Line(**line) for line in state["history"]]
        speaker, models = session_voice(state)
        turn = run_turn(scenario, history, reply, state["mood"], api_key(),
                        client=client, speaker=speaker, last=last, models=models,
                        past=[MoodChange(**change) for change in state["moments"]])
        if turn.speech_error:
            logger.warning("Live turn has no audio: %s", turn.speech_error)
        version = state["version"] + 1
        result = TurnResponse(
            id=str(sid), version=version, text=turn.text,
            history=[*history, Line("agent", turn.reply), Line("customer", turn.text)],
            previous_mood=turn.change.previous, mood=turn.change.mood,
            reason=turn.change.reason, probabilities=turn.probabilities,
            speech=turn.clip and Speech.of(turn.clip),
            timings_ms=turn.timings_ms,
            finished=last or (scenario.playbook.replies is None and turn.change.mood == "Relieved"),
            scenario=state["scenario"], language=state["language"],
        )
        completed = result.model_dump(include={"history", "mood", "finished"})
        completed["moments"] = [*state["moments"], asdict(turn.change)]
        return result
    except NoSpeechError:
        raise HTTPException(422, "No words were recognised. Speak clearly and try again.") from None
    except SarvamError as error:
        logger.warning("Live turn failed: %s", error)
        raise HTTPException(502, "The live turn failed. Try again.") from None
    finally:
        sessions.release(str(sid), lease, completed)
