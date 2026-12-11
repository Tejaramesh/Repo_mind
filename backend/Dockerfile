FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.5.* \
    && useradd --create-home --uid 10001 repomind

WORKDIR /srv
COPY backend/pyproject.toml backend/uv.lock backend/README.md* ./backend/
RUN uv sync --frozen --no-dev --project backend

COPY backend ./backend
ENV PATH="/srv/backend/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
USER repomind

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
