FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.7.13 /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY apps/api apps/api
COPY scenarios scenarios
RUN uv sync --locked --all-packages --no-dev --no-cache
RUN install -d -m 0700 -o 10001 /srv/private
USER 10001
CMD ["/srv/.venv/bin/uvicorn", "app.main:app", "--app-dir", "apps/api", "--host", "0.0.0.0", "--port", "8000"]
