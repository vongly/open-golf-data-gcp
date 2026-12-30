from types import SimpleNamespace
from unittest.mock import Mock

import pyarrow as pa
import pytest

import pipelines.open_golf_course_details_to_gcs as pipeline_module


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        (pa.table({"_dlt_unique_key_hash": ["first", "second", "first"]}), {"first", "second"}),
        (pa.table({"_dlt_unique_key_hash": []}), set()),
        (None, None),
    ],
)
def test_pipeline_uses_arrow_query_result_for_existing_keys(monkeypatch, table, expected):
    monkeypatch.setattr(pipeline_module, "_get_course_ids", lambda states, api_key: ["course-1"])
    query = Mock(return_value=table)
    monkeypatch.setattr(pipeline_module, "query_gcs", query)
    monkeypatch.setattr(
        pipeline_module,
        "dlt",
        SimpleNamespace(
            config={
                "open_golf_course_details_to_gcs.destination.filesystem": {
                    "bucket_url": "gs://test-bucket"
                }
            }
        ),
    )
    call = Mock()
    monkeypatch.setattr(pipeline_module, "OpenGolfCourseDetailsCall", call)
    monkeypatch.setattr(pipeline_module, "APIResource", Mock())
    pipeline = Mock()
    monkeypatch.setattr(pipeline_module, "Pipeline", pipeline)

    pipeline_module.open_golf_course_details_to_gcs(["CO"], api_key="test-key")

    query.assert_called_once()
    assert call.call_args.kwargs["existing_primary_keys"] == expected
    pipeline.return_value.run_pipeline.assert_called_once()
