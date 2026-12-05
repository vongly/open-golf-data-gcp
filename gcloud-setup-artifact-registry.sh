#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -f .env.gcloud ]]; then
  echo "Missing .env.gcloud" >&2
  exit 1
fi

set -a
source ./.env.gcloud
set +a

: "${PROJECT_ID:?Set PROJECT_ID in .env.gcloud}"
: "${REGION:?Set REGION in .env.gcloud}"
: "${REPO:?Set REPO in .env.gcloud}"

gcloud auth list --filter="status:ACTIVE" --format="value(account)" >/dev/null
gcloud config set project "$PROJECT_ID"

if ! ENABLED_SERVICES="$(gcloud services list --enabled \
  --project="$PROJECT_ID" \
  --filter="config.name=artifactregistry.googleapis.com" \
  --format="value(config.name)")"; then
  echo "Could not check enabled Google Cloud services for project '$PROJECT_ID'." >&2
  exit 1
fi

if [[ "$ENABLED_SERVICES" != *"artifactregistry.googleapis.com"* ]]; then
  if ! gcloud services enable artifactregistry.googleapis.com \
    --project="$PROJECT_ID"; then
    echo "Could not enable the Artifact Registry API for project '$PROJECT_ID'." >&2
    exit 1
  fi
fi

if ! REPOSITORIES="$(gcloud artifacts repositories list \
  --location="$REGION" \
  --project="$PROJECT_ID" \
  --format="value(name)")"; then
  echo "Could not check Artifact Registry repositories in '$REGION'; no repository was created." >&2
  exit 1
fi

EXPECTED_REPOSITORY="projects/$PROJECT_ID/locations/$REGION/repositories/$REPO"
while IFS= read -r existing_repository; do
  if [[ "$existing_repository" == "$EXPECTED_REPOSITORY" ]]; then
    echo "Artifact Registry repository '$REPO' already exists in '$REGION'; stopping without changes."
    exit 0
  fi
done <<< "$REPOSITORIES"

if ! gcloud artifacts repositories create "$REPO" \
  --repository-format=docker \
  --location="$REGION" \
  --description="Open Golf Data container images" \
  --project="$PROJECT_ID"; then
  echo "Failed to create Artifact Registry repository '$REPO' in '$REGION'." >&2
  exit 1
fi

gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet

echo "Ready to push to: $REGION-docker.pkg.dev/$PROJECT_ID/$REPO/open-golf-data"