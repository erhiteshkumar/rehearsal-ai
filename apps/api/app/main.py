from fastapi import FastAPI

from app.routes import health, scenarios

app = FastAPI(title="Rehearsal AI", docs_url="/api/docs", openapi_url="/api/openapi.json",
              redoc_url=None, swagger_ui_oauth2_redirect_url=None)
app.include_router(health.router, prefix="/api")
app.include_router(scenarios.router, prefix="/api")
