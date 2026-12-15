"""The twinseed command line."""

import argparse
import sys

from twinseed import parcel_desk


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="twinseed",
        description=(
            "Compare two settings of a coding-agent harness on the same tasks, "
            "graded independently."
        ),
    )
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.add_parser(
        "parcel-desk",
        help="clone the pinned parcel-desk if needed, verify it and print its path",
    )
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    path = parcel_desk.clone_path()
    try:
        parcel_desk.fetch(path)
    except parcel_desk.PinError as error:
        print(f"twinseed: {error}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
