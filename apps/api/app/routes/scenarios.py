from functools import lru_cache
import os
from pathlib import Path

from contracts.scenario import Scenario
from fastapi import APIRouter, HTTPException
from pydantic import ValidationError
from scenario_engine import load_scenario

router = APIRouter()
DEFAULT_SCENARIOS_DIR = Path(__file__).resolve().parents[4] / "scenarios"


def get_scenarios_dir() -> Path:
    configured = os.getenv("SCENARIOS_DIR")
    return Path(configured).resolve() if configured else DEFAULT_SCENARIOS_DIR


@lru_cache(maxsize=32)
def _load_cached_scenario(path: Path) -> Scenario:
    return load_scenario(path)


@router.get("/scenarios/delayed-order")
def delayed_order() -> Scenario:
    path = get_scenarios_dir() / "customer-support" / "delayed-order.json"
    try:
        return _load_cached_scenario(path)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Scenario not found.") from None
    except (ValidationError, ValueError):
        raise HTTPException(status_code=500, detail="Invalid scenario definition.") from None
