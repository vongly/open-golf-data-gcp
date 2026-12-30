from datetime import datetime

import pytest
from sqlalchemy import text

from utils.connections.database import DatabaseCall, connect_to_db


@pytest.fixture
def sqlite_engine():
    engine = connect_to_db("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE events (
                    id INTEGER PRIMARY KEY,
                    event_name TEXT NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO events (id, event_name)
                VALUES
                    (1, 'created'),
                    (2, 'updated'),
                    (3, 'deleted'),
                    (4, 'completed')
                """
            )
        )

    yield engine
    engine.dispose()


def test_connect_to_db_returns_engine():
    engine = connect_to_db("sqlite:///:memory:")

    try:
        with engine.connect() as connection:
            assert connection.closed is False
    finally:
        engine.dispose()


def test_database_call_yields_rows_and_processing_timestamp(sqlite_engine):
    records = list(
        DatabaseCall(sqlite_engine).yield_records(
            schema=None,
            object="events",
        )
    )

    assert [record["id"] for record in records] == [1, 2, 3, 4]
    assert all(isinstance(record["_dlt_processed_utc"], datetime) for record in records)


def test_database_call_applies_where_clause(sqlite_engine):
    records = list(
        DatabaseCall(sqlite_engine).yield_records(
            schema=None,
            object="events",
            where_clause="id = 4",
        )
    )

    assert [record["event_name"] for record in records] == ["completed"]


def test_database_call_applies_incremental_cursor(sqlite_engine):
    records = list(
        DatabaseCall(sqlite_engine).yield_records(
            schema=None,
            object="events",
            incremental={"attribute": "id", "value": 2},
        )
    )

    assert [record["id"] for record in records] == [3, 4]


def test_database_call_limits_test_records(sqlite_engine):
    records = list(
        DatabaseCall(sqlite_engine, test=True, test_limit=2).yield_records(
            schema=None,
            object="events",
        )
    )

    assert [record["id"] for record in records] == [1, 2]
