from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from app.routes import health, interviews, scenarios, turns, voicelab

load_dotenv(Path(__file__).resolve().parents[3] / ".env.local")

app = FastAPI(title="Rehearsal AI", docs_url="/api/docs", openapi_url="/api/openapi.json",
              redoc_url=None, swagger_ui_oauth2_redirect_url=None)
app.include_router(health.router, prefix="/api")
app.include_router(scenarios.router, prefix="/api")
app.include_router(interviews.router, prefix="/api")
app.include_router(turns.router, prefix="/api")
app.include_router(voicelab.router, prefix="/api")
