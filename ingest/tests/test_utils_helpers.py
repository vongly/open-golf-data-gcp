import warnings

import duckdb

from ingest.utils.helpers import query_gcs


def test_query_gcs_returns_arrow_without_extra_copy_warning(monkeypatch):
    connection = duckdb.connect(":memory:")

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            connection.close()

        def execute(self, query):
            if query.startswith("select"):
                return connection.execute(query)
            return self

        def sql(self, query):
            return connection.sql(query)

    monkeypatch.setattr(duckdb, "connect", lambda *args: Connection())

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = query_gcs("select 42 as id")

    assert result is not None
    assert result.to_pylist() == [{"id": 42}]
    assert not any("Arrow output on a DB-API result" in str(w.message) for w in caught)
