# API container: uv-managed Python, src layout (backend/src/hr_assistant).
# Build context is the repo root (compose passes context: ..).

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app/backend

# Cache layer: install dependencies first from the lockfile.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Then the source + runtime config (config-test = gate off, for the
# disposable fake-LLM stack in infra/docker-compose.test.yml).
COPY backend ./
COPY config /app/config
COPY config-test /app/config-test
COPY VERSION /app/VERSION
RUN uv sync --frozen --no-dev

EXPOSE 8000

# CWD is /app/backend: CONFIG_DIR points at /app/config, model cache at /app/.cache.
ENV CONFIG_DIR=/app/config
CMD ["uv", "run", "uvicorn", "hr_assistant.main:app", "--host", "0.0.0.0", "--port", "8000"]
