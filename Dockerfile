FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS base

ENV HOME=/home/app \
    UV_PROJECT_ENVIRONMENT=/home/app/.venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/home/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /home/app

# Copy dependency definitions
COPY pyproject.toml uv.lock ./

# Install build dependencies, Google Cloud CLI, and Python environment
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        build-essential \
        libpq-dev \
        curl \
        gnupg \
        ca-certificates \
    && echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" \
        > /etc/apt/sources.list.d/google-cloud-sdk.list \
    && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg \
        | gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg \
    && apt-get update \
    && CLOUDSDK_SKIP_PY_COMPILATION=1 apt-get install --no-install-recommends -y \
        libpq5 \
        google-cloud-cli \
    && uv sync --no-cache --frozen --no-dev --no-install-project \
    && apt-get purge -y --auto-remove build-essential libpq-dev curl gnupg \
    && rm -rf /var/lib/apt/lists/*

# Verify installations
RUN dbt --version \
    && python -c "from dbt.cli.main import cli; print('dbt import successful')" \
    && gcloud --version

# Create non-root application user and directories
RUN useradd --create-home --uid 10001 app \
    && mkdir -p \
        /home/app/.dlt \
        /home/app/.config/gcloud \
        /var/dlt/pipelines \
    && chown -R app:app /home/app /var/dlt/pipelines

# Copy shared runner
COPY --chown=app:app run_pipeline.py ./run_pipeline.py

# Run as non-root application user
USER app

WORKDIR /home/app

FROM base AS ingest
RUN mkdir -p /home/app/ingest/.dlt/pipelines
COPY --chown=app:app ingest/ ./ingest/

FROM base AS transform
COPY --chown=app:app transform/ ./transform/

FROM ingest AS combined
COPY --chown=app:app transform/ ./transform/
