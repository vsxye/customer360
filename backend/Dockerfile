FROM python:3.11-slim

WORKDIR /app

# Install uv for fast, repeatable dependency installation
COPY --from=ghcr.io/astral-sh/uv:0.5.14 /uv /uvx /bin/

COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev --locked

COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "waitress-serve", "--listen=0.0.0.0:8000", "--threads=8", "--connection-limit=160", "--max-request-body-size=131072", "app.main:app"]
