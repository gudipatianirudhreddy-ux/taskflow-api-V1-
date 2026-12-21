FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_CACHE=1 \
    PATH="/taskapi/.venv/bin:$PATH"

WORKDIR /taskapi

# Install uv and the locked project dependencies.
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev --no-install-project

# Copy application source after dependencies to preserve Docker layer caching.
COPY app ./app
COPY alembic ./alembic
COPY "how 4c8a0b6alembic.ini  alembic.ini" ./alembic.ini

EXPOSE 8080

# Cloud Run injects PORT; use a shell so the variable is expanded.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
