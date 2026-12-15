"""The twinseed command line."""

import argparse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="twinseed",
        description=(
            "Compare two settings of a coding-agent harness on the same tasks, "
            "graded independently."
        ),
    )
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
