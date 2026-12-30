
import argparse
import os
import subprocess
import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
INGEST_DIR = PROJECT_DIR / "ingest"
DBT_PROJECT_DIR = PROJECT_DIR / "transform" / "open_golf_data"
VENV_BIN_DIR = PROJECT_DIR / ".venv" / ("Scripts" if os.name == "nt" else "bin")
PROJECT_PYTHON = VENV_BIN_DIR / ("python.exe" if os.name == "nt" else "python")
PROJECT_DBT = VENV_BIN_DIR / ("dbt.exe" if os.name == "nt" else "dbt")
INGESTION_SCRIPTS = {
    script.stem: script for script in INGEST_DIR.glob("*.py")
}

def split_passthrough_arguments(
    arguments: list[str],
) -> tuple[list[str], list[str], list[str]]:
    runner_args = []
    ingestion_args = []
    dbt_args = []
    current_args = runner_args

    for argument in arguments:
        if argument == "--ingestion-args":
            current_args = ingestion_args
        elif argument == "--dbt-args":
            current_args = dbt_args
        else:
            current_args.append(argument)

    return runner_args, ingestion_args, dbt_args


def dbt_command() -> list[str]:
    if PROJECT_DBT.is_file():
        return [str(PROJECT_DBT)]
    if PROJECT_PYTHON.is_file():
        return [
            str(PROJECT_PYTHON),
            "-c",
            "from dbt.cli.main import cli; cli()",
        ]
    return ["dbt"]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run an ingestion entry point, dbt build, or full.",
        epilog=(
            "Pass extra script flags directly, or use --ingestion-args and "
            "--dbt-args to route any flags without runner-option conflicts."
        ),
    )
    parser.add_argument(
        "action",
        choices=("ingestion", "dbt", "full"),
        help="Pipeline step to run.",
    )
    parser.add_argument(
        "--ingestion",
        choices=sorted(INGESTION_SCRIPTS),
        help="Ingestion runner to execute (required for ingestion or full).",
    )
    parser.add_argument(
        "--dbt-target",
        default="prod",
        metavar="TARGET",
        help="dbt profile target to use (default: prod).",
    )
    runner_args, ingestion_args, dbt_args = split_passthrough_arguments(
        sys.argv[1:]
    )
    args, forwarded_args = parser.parse_known_args(runner_args)

    if args.action in ("ingestion", "full") and not args.ingestion:
        parser.error("--ingestion is required for the ingestion and full actions")
    if args.action == "dbt" and args.ingestion:
        parser.error("--ingestion can only be used with the ingestion or full actions")
    if args.action == "dbt" and ingestion_args:
        parser.error("--ingestion-args can only be used with ingestion or full")
    if args.action == "ingestion" and dbt_args:
        parser.error("--dbt-args can only be used with dbt or full")

    if args.action in ("ingestion", "full"):
        ingestion_command = [
            str(PROJECT_PYTHON) if PROJECT_PYTHON.is_file() else sys.executable,
            str(INGESTION_SCRIPTS[args.ingestion]),
            *forwarded_args,
            *ingestion_args,
        ]
        ingestion_env = os.environ.copy()
        existing_pythonpath = ingestion_env.get("PYTHONPATH")
        ingestion_env["PYTHONPATH"] = os.pathsep.join(
            [str(PROJECT_DIR), existing_pythonpath] if existing_pythonpath else [str(PROJECT_DIR)]
        )
        try:
            subprocess.run(
                ingestion_command,
                cwd=INGEST_DIR,
                env=ingestion_env,
                check=True,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            print(error.stdout or "", file=sys.stdout, flush=True)
            print(error.stderr or "", file=sys.stderr, flush=True)
            raise

    if args.action in ("dbt", "full"):
        forwarded_dbt_args = [*forwarded_args, *dbt_args] if args.action == "dbt" else dbt_args
        subprocess.run(
            [
                *dbt_command(),
                "build",
                "--project-dir",
                str(DBT_PROJECT_DIR),
                "--profiles-dir",
                str(DBT_PROJECT_DIR),
                "--target",
                args.dbt_target,
                *forwarded_dbt_args,
            ],
            cwd=DBT_PROJECT_DIR,
            check=True,
        )

if __name__ == "__main__":
    main()
