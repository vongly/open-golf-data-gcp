import argparse

from pipelines.open_golf_course_details_to_gcs import open_golf_course_details_to_gcs

if __name__ == "__main__":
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
    args = parser.parse_args()

    open_golf_course_details_to_gcs(states=args.states)
