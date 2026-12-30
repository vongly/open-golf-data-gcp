import os
import subprocess
import sys
from pathlib import Path

import pytest

import run_pipeline


def test_full_action_runs_ingestion_then_dbt(monkeypatch):
    commands = []

    def record_command(*args, **kwargs):
        commands.append((args, kwargs))

    monkeypatch.setattr(run_pipeline.subprocess, "run", record_command)
    monkeypatch.setattr(run_pipeline, "dbt_command", lambda: ["dbt"])
    monkeypatch.setattr(run_pipeline, "PROJECT_PYTHON", Path("/does/not/exist"))
    monkeypatch.setenv("PYTHONPATH", "/existing/path")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_pipeline.py",
            "full",
            "--ingestion",
            "run_course_details",
            "--dbt-target",
            "prod",
            "--ingestion-args",
            "--states",
            "CO",
            "MO",
            "--dbt-args",
            "--fail-fast",
        ],
    )

    run_pipeline.main()

    ingestion_env = commands[0][1].pop("env")
    assert ingestion_env["PYTHONPATH"] == os.pathsep.join(
        [str(run_pipeline.PROJECT_DIR), "/existing/path"]
    )
    assert commands == [
        (
            (
                [
                    sys.executable,
                    str(run_pipeline.INGEST_DIR / "run_course_details.py"),
                    "--states",
                    "CO",
                    "MO",
                ],
            ),
            {"cwd": run_pipeline.INGEST_DIR, "check": True, "text": True},
        ),
        (
            (
                [
                    "dbt",
                    "build",
                    "--project-dir",
                    str(run_pipeline.DBT_PROJECT_DIR),
                    "--profiles-dir",
                    str(run_pipeline.DBT_PROJECT_DIR),
                    "--target",
                    "prod",
                    "--fail-fast",
                ],
            ),
            {"cwd": run_pipeline.DBT_PROJECT_DIR, "check": True},
        ),
    ]


def test_ingestion_failure_stops_full_pipeline(monkeypatch):
    commands = []

    def fail_ingestion(*args, **kwargs):
        commands.append((args, kwargs))
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(run_pipeline.subprocess, "run", fail_ingestion)
    monkeypatch.setattr(run_pipeline, "PROJECT_PYTHON", Path("/does/not/exist"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_pipeline.py",
            "full",
            "--ingestion",
            "run_course_details",
        ],
    )

    with pytest.raises(subprocess.CalledProcessError):
        run_pipeline.main()

    assert len(commands) == 1


def test_ingestion_entry_point_imports_without_pythonpath():
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [
            sys.executable,
            str(run_pipeline.PROJECT_DIR / "run_pipeline.py"),
            "ingestion",
            "--ingestion",
            "run_course_details",
            "--ingestion-args",
            "--help",
        ],
        cwd=run_pipeline.PROJECT_DIR,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "Load golf course details" in result.stdout
