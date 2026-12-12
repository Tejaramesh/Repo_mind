FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.5.* \
    && useradd --create-home --uid 10001 repomind

WORKDIR /srv
# Install dependencies first so this layer is cached. The project itself is not installed here:
# its source is copied below, and the app runs from the source directory.
COPY backend/pyproject.toml backend/uv.lock backend/README.md* ./backend/
RUN uv sync --frozen --no-dev --no-install-project --project backend

COPY backend ./backend
ENV PATH="/srv/backend/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
WORKDIR /srv/backend
USER repomind

# Apply migrations with the owner role (DATABASE_OWNER_URL), then start the API.
# APP_RUN_WORKER=1 runs the indexing worker inside this process (hosts without a worker service).
CMD ["sh", "-c", "alembic -c alembic.ini upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
