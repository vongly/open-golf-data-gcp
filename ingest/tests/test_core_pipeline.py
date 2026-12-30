import json
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import core.pipeline as pipeline_module
from core.pipeline import Pipeline


@pytest.fixture
def make_pipeline(monkeypatch):
    pipeline_client = Mock()
    pipeline_calls = []

    def fake_dlt_pipeline(**kwargs):
        pipeline_calls.append(kwargs)
        return pipeline_client

    monkeypatch.setattr(pipeline_module.dlt, "pipeline", fake_dlt_pipeline)

    def _make_pipeline(**kwargs):
        options = {
            "resources": "open_golf_course_details",
            "pipeline_name": "open_golf_course_details_to_gcs",
            "destination": "filesystem",
            "dataset": "open_golf_course_details_to_gcs",
            "pipelines_dir": "/tmp/test-pipelines",
        }
        options.update(kwargs)
        return Pipeline(**options), pipeline_client, pipeline_calls

    return _make_pipeline


def make_job(table, file_path, **attributes):
    job = {
        "job_file_info": SimpleNamespace(table_name=table),
        "state": "completed",
        "file_path": str(file_path),
        "file_size": 2_000_000,
        "elapsed": 1.234,
        "file_id": f"{table}-file",
    }
    job.update(attributes)
    return SimpleNamespace(**job)


def test_initialization_creates_dlt_pipeline_and_normalizes_resources(make_pipeline):
    resource = object()

    pipeline, _, pipeline_calls = make_pipeline(resources=resource)

    assert pipeline.resources == [resource]
    assert pipeline.pipeline_name == "open_golf_course_details_to_gcs"
    assert pipeline.file_format == "parquet"
    assert pipeline_calls == [
        {
            "pipeline_name": "open_golf_course_details_to_gcs",
            "destination": "filesystem",
            "dataset_name": "open_golf_course_details_to_gcs",
            "pipelines_dir": "/tmp/test-pipelines",
        }
    ]


def test_initialization_keeps_resource_list_and_configures_destination_env(
    make_pipeline,
    monkeypatch,
):
    monkeypatch.delenv("TEST_PIPELINE_DESTINATION", raising=False)
    resources = [object(), object()]

    pipeline, _, _ = make_pipeline(
        resources=resources,
        file_format="jsonl",
        TEST_PIPELINE_DESTINATION="test-bucket",
    )

    assert pipeline.resources == resources
    assert pipeline.file_format == "jsonl"
    assert pipeline.pipeline_name == "open_golf_course_details_to_gcs"
    assert pipeline.destination_env == {"TEST_PIPELINE_DESTINATION": "test-bucket"}
    assert "TEST_PIPELINE_DESTINATION" not in os.environ


def test_run_pipeline_collects_counts_and_sorts_jobs(
    make_pipeline,
    monkeypatch,
    tmp_path,
):
    course_details_job = make_job(
        "open_golf_course_details",
        tmp_path / "open_golf_course_details.parquet",
    )
    climate_job = make_job(
        "open_golf_course_details__climate__monthly",
        tmp_path / "open_golf_course_details__climate__monthly.parquet",
    )
    holes_job = make_job(
        "open_golf_course_details__holes_data",
        tmp_path / "open_golf_course_details__holes_data.parquet",
        state="failed",
    )

    pipeline, pipeline_client, _ = make_pipeline(
        resources=["course-details-resource"],
    )
    pipeline_client.run.return_value.load_packages = [
        SimpleNamespace(
            jobs={
                "completed_jobs": [course_details_job, climate_job],
                "failed_jobs": [holes_job],
            }
        )
    ]

    duckdb_result = Mock()
    duckdb_result.fetchall.return_value = [[3]]
    duckdb_sql = Mock(return_value=duckdb_result)
    monkeypatch.setattr(pipeline_module.duckdb, "sql", duckdb_sql)

    pipeline.run_pipeline()

    pipeline_client.run.assert_called_once_with(
        ["course-details-resource"],
        loader_file_format="parquet",
    )
    assert [job["table"] for job in pipeline.jobs] == [
        "open_golf_course_details",
        "open_golf_course_details__climate__monthly",
        "open_golf_course_details__holes_data",
    ]
    assert {job["table"]: job["records"] for job in pipeline.jobs} == {
        "open_golf_course_details": 3,
        "open_golf_course_details__climate__monthly": 3,
        "open_golf_course_details__holes_data": 3,
    }

    course_details_job = pipeline.jobs[0]
    assert course_details_job["state"] == "completed"
    assert course_details_job["MB"] == 2.0
    assert course_details_job["seconds_elapsed"] == 1.23
    assert course_details_job["file_id"] == "open_golf_course_details-file"
    assert json.loads(pipeline.jobs_json) == pipeline.jobs
    assert duckdb_sql.call_count == 3
    assert all(
        "read_parquet" in sql_call.args[0]
        for sql_call in duckdb_sql.call_args_list
    )


def test_run_pipeline_handles_packages_without_jobs(make_pipeline):
    pipeline, pipeline_client, _ = make_pipeline()
    pipeline_client.run.return_value.load_packages = [
        SimpleNamespace(jobs={})
    ]

    pipeline.run_pipeline()

    assert pipeline.jobs == []
    assert pipeline.jobs_json == "[]"


def test_print_output_prints_json(capsys, make_pipeline):
    pipeline, _, _ = make_pipeline()
    pipeline.jobs_json = '[{"table": "open_golf_course_details"}]'

    pipeline.print_output()

    assert capsys.readouterr().out == '[{"table": "open_golf_course_details"}]\n'
