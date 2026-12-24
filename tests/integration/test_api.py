import asyncio
import json
from pathlib import Path

import jsonschema
import pytest
from app.main import app
from contracts.scenario import Scenario
import httpx
from pydantic import ValidationError
from scenario_engine import load_scenario

ROOT = Path(__file__).resolve().parents[2]


def get(path):
    async def fetch():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(path)
            response.raise_for_status()
            return response

    return asyncio.run(fetch())


def test_health():
    assert get("/api/health").json() == {"status": "ok", "service": "rehearsal-ai"}


def test_scenario_contract():
    schema = json.loads((ROOT / "scenarios/schema.json").read_text())
    assert schema == Scenario.model_json_schema()
    for path in (ROOT / "scenarios").glob("*/*.json"):
        jsonschema.validate(load_scenario(path).model_dump(), schema)


def test_walkthrough():
    data = json.loads((ROOT / "scenarios/customer-support/delayed-order.json").read_text())
    assert get("/api/scenarios/delayed-order").json() == data
    assert [turn["mood"] for turn in data["turns"]] == ["Frustrated", "Neutral", "Relieved"]
    data["turns"][0]["reply"] = None
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


def test_missing_scenario_returns_404(monkeypatch, tmp_path):
    from app.routes import scenarios as scenarios_route

    scenarios_route._load_cached_scenario.cache_clear()
    monkeypatch.setenv("SCENARIOS_DIR", str(tmp_path))

    async def fetch():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/api/scenarios/delayed-order")

    response = asyncio.run(fetch())
    scenarios_route._load_cached_scenario.cache_clear()
    assert response.status_code == 404
    assert response.json() == {"detail": "Scenario not found."}
