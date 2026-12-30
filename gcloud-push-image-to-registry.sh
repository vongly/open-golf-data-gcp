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
: "${INGEST_IMAGE_BASE:?Set INGEST_IMAGE_BASE in .env.gcloud}"
: "${TRANSFORM_IMAGE_BASE:?Set TRANSFORM_IMAGE_BASE in .env.gcloud}"

case "${1:-}" in
  ingest)
    IMAGE_BASE="$INGEST_IMAGE_BASE"
    ;;
  transform)
    IMAGE_BASE="$TRANSFORM_IMAGE_BASE"
    ;;
  *)
    echo "Usage: $0 {ingest|transform}" >&2
    exit 1
    ;;
esac

gcloud config set project "$PROJECT_ID" --quiet

TAG="$(date -u +%Y%m%d-%H%M%S)"
IMAGE="${IMAGE_BASE}:${TAG}"

docker buildx build \
  --platform linux/amd64 \
  --target "$1" \
  --tag "$IMAGE" \
  --load .

docker push "$IMAGE"

echo "Pushed $IMAGE"
