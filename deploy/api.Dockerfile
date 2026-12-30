# The agent and its API. Build from the project root: docker compose -f deploy/compose.yml build
FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

FROM python:3.14-slim-trixie
RUN useradd --uid 10001 --create-home app && mkdir -p /app/data && chown app:app /app/data
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY harness ./harness
RUN python -m compileall -q harness
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8010
CMD ["python", "-m", "harness.api", "--host", "0.0.0.0", "--data", "/app/data"]
