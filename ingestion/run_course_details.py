import argparse

from pipelines.open_golf_course_details_to_gcs import open_golf_course_details_to_gcs

if __name__ == "__main__":
    def parse_bool(value: str) -> bool:
        normalized = value.lower()
        if normalized in ("true", "false"):
            return normalized == "true"
        raise argparse.ArgumentTypeError("Expected True or False")

    parser = argparse.ArgumentParser(
        description="Load golf course details for the selected states."
    )
    parser.add_argument(
        "--states",
        nargs="+",
        default=["CO", "MO"],
        metavar="STATE",
        help="One or more state codes (default: CO MO).",
    )

    parser.add_argument(
        "--test",
        type=parse_bool,
        default=False,
        metavar="BOOL",
        help="Enable test mode (True or False; default: False).",
    )

    args = parser.parse_args()

    open_golf_course_details_to_gcs(
        states=args.states, 
        test=args.test,
    )
