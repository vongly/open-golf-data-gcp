from pathlib import Path
import os

PROJECT_DIRECTORY = Path(__file__).resolve().parents[0]

PIPELINES_DIR = os.getenv("PIPELINES_DIR")

OPEN_GOLF_KEY = os.getenv("OPEN_GOLF_KEY")

GCS_PIPELINE_STAGING_BUCKET_URL = os.getenv("GCS_PIPELINE_STAGING_BUCKET_URL")
GCS_PIPELINE_STAGING_ENDPOINT_URL = os.getenv("GCS_PIPELINE_STAGING_ENDPOINT_URL")

OPEN_GOLF_RAW_SCHEMA = os.getenv("OPEN_GOLF_RAW_SCHEMA")

GCS_ACCESS_KEY = os.getenv("GCS_ACCESS_KEY")
GCS_SECRET_KEY = os.getenv("GCS_SECRET_KEY")

if __name__ == "__main__":
    print(*globals().keys(), sep="\n")