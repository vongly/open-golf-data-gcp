import httpx
import time

from core.pipeline import Pipeline
from utils.resources.api import APIResource

from utils.connections.open_golf_course_details import OpenGolfCourseDetailsCall
from utils.helpers import load_existing_primary_keys 

import dlt

from config import (
    OPEN_GOLF_KEY, 
)


def open_golf_course_details_to_gcs(
    states: list[str],
    api_key: str | None = OPEN_GOLF_KEY,
    test: bool = False,
):

    def _get_course_ids(states: list[str]) -> list[str]:
        course_ids = []
        limit = 500

        if test:
            states = [states[0]]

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

    if test:
        pipeline_name = "_test_open_golf_course_details_to_gcs"
    else:
        pipeline_name = "open_golf_course_details_to_gcs"

    table_name = "open_golf_course_details"

    bucket_url_base = dlt.config["open_golf_course_details_to_gcs.destination.filesystem"]["bucket_url"]
    bucket_url = f"{bucket_url_base}/{pipeline_name}/{table_name}"

    existing_primary_keys = load_existing_primary_keys(primary_key="_dlt_unique_key_hash", endpoint=bucket_url)

    call = OpenGolfCourseDetailsCall(
        api_key=api_key,
        existing_primary_keys=existing_primary_keys,
        test=test,
    )

    course_ids = sorted(set(_get_course_ids(states)))

    if test:
        course_ids = [course_ids[0]]

    resources = APIResource(
            object=course_ids,
            call=call,
            write_disposition="append",
            table_name=table_name,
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
