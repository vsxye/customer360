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

CMD ["uv", "run", "--no-sync", "python", "-m", "app.main"]
