# API container: uv-managed Python, installs the full project (backend package).
# Build context is the repo root (compose passes context: ..).

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy

# uv is the project's package manager (AGENTS.md stack).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Cache layer: install dependencies first from the lockfile.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Then the source.
COPY backend ./backend
COPY config ./config
COPY data ./data
COPY eval ./eval
RUN uv sync --frozen --no-dev

EXPOSE 8000

# --no-dev sync already built the env; run uvicorn from it.
CMD ["uv", "run", "uvicorn", "backend.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
