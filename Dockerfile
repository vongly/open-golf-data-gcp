FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN apt-get update \
    && apt-get install --no-install-recommends -y build-essential libpq-dev \
    && uv sync --no-cache --frozen --no-dev --no-install-project \
    && apt-get purge -y --auto-remove build-essential libpq-dev \
    && apt-get install --no-install-recommends -y libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Verify dbt is installed and its Python CLI imports successfully.
RUN dbt --version \
    && python -c "from dbt.cli.main import cli; print('dbt import successful')"

RUN useradd --create-home --uid 10001 app \
    && mkdir -p /app/ingestion/.dlt/pipelines \
    && chown app:app /app/ingestion/.dlt /app/ingestion/.dlt/pipelines

COPY --chown=app:app ingestion/ /app/ingestion/
COPY --chown=app:app transformation/ /app/transformation/

ENV PYTHONDONTWRITEBYTECODE=1

USER app
