FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    ARROW_USER_SIMD_LEVEL=NONE

WORKDIR /app

COPY docker/requirements-backend.txt /app/docker/requirements-backend.txt
RUN pip install --upgrade pip && pip install -r /app/docker/requirements-backend.txt

COPY alembic.ini /app/alembic.ini
COPY migrations /app/migrations
COPY backend /app/backend
COPY scripts /app/scripts

RUN mkdir -p /app/exports

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && python scripts/seed_sources.py && uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
