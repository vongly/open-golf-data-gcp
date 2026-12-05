#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -f .env.gcloud ]]; then
  echo "Missing .env.gcloud in the project directory." >&2
  exit 1
fi

set -a
source ./.env.gcloud
set +a

: "${PROJECT_ID:?Set PROJECT_ID in .env.gcloud}"
: "${REGION:?Set REGION in .env.gcloud}"
: "${REPO:?Set REPO in .env.gcloud}"
: "${IMAGE_BASE:?Set IMAGE_BASE in .env.gcloud}"

gcloud config set project "$PROJECT_ID" --quiet

TAG="$(date -u +%Y%m%d-%H%M%S)"
IMAGE="${IMAGE_BASE}:${TAG}"

docker buildx build \
  --platform linux/amd64 \
  --tag "$IMAGE" \
  --load .

docker push "$IMAGE"

echo "Pushed $IMAGE"
