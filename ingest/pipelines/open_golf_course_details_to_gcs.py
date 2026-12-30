import httpx
import time

from core.pipeline import Pipeline
from utils.resources.api import APIResource

from utils.connections.open_golf_course_details import OpenGolfCourseDetailsCall
from utils.helpers import query_gcs 

import dlt

from config import (
    OPEN_GOLF_KEY, 
)


TABLE_NAME = "open_golf_course_details"
PIPELINE_NAME = "open_golf_course_details_to_gcs"


def _get_course_ids(
    states: list[str],
    api_key: str,
) -> list[str]:
    course_ids = []
    limit = 500

    for state in states:
        offset = 0

        while True:
            response = httpx.get(
                f"https://api.opengolfapi.org/v1/courses/state/{state}?limit={limit}&offset={offset}",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()

            course_ids.extend([course["id"] for course in data["courses"]])
            
            if len(data['courses']) < limit:
                break

            offset += limit
            time.sleep(0.5)

    return course_ids

def open_golf_course_details_to_gcs(
    states: list[str],
    api_key: str | None = OPEN_GOLF_KEY,
    test: bool = False,
):

    if not api_key:
        raise ValueError("An OpenGolf API key is required")

    pipeline_name = f"{'_test_' if test else ''}{PIPELINE_NAME}"
    states = states if not test else states [:1]

    course_ids = _get_course_ids(states, api_key)
    course_ids = course_ids[:1] if test else course_ids

    if not course_ids:
        raise ValueError("No course IDs found for the requested states")

    bucket_url_base = dlt.config[f"{PIPELINE_NAME}.destination.filesystem"]["bucket_url"]
    bucket_url = f"{bucket_url_base}/{pipeline_name}/{TABLE_NAME}"

    existing_primary_keys_table = (
        query_gcs(
            query=f"""
                SELECT DISTINCT _dlt_unique_key_hash
                FROM read_parquet('{bucket_url}/*.parquet')
            """
        )
        if not test else
        None
    )

    existing_primary_keys = (
        {str(key) for key in existing_primary_keys_table["_dlt_unique_key_hash"].to_pylist()}
        if existing_primary_keys_table is not None
        else None
    )

    call = OpenGolfCourseDetailsCall(
        api_key=api_key,
        existing_primary_keys=existing_primary_keys,
        test=test,
    )

    resources = APIResource(
            object=course_ids,
            call=call,
            write_disposition="append",
            table_name=TABLE_NAME,
            primary_key="_dlt_unique_key_hash", # Hint only -> enforced by api call function and not dlt resource
        ).create_resource()

    pipeline = Pipeline(
        resources=resources,
        pipeline_name=pipeline_name,
        destination="filesystem",
        dataset="open_golf_course_details_to_gcs",
    )

    try:
        pipeline.run_pipeline()
        pipeline.print_output()

    except Exception as e:
        raise e
