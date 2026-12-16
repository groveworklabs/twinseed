"""The twinseed command line."""

import argparse
import json
import sys
from pathlib import Path

from twinseed import grader, parcel_desk, qualification, tasks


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
    qualify = commands.add_parser(
        "qualify",
        help="qualify tasks through the grader; all under tasks/ by default",
    )
    qualify.add_argument("tasks", nargs="*", type=Path, metavar="task-directory")
    commands.add_parser(
        "manifest", help=f"write the hashed task manifest, {tasks.MANIFEST}"
    )
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    path = parcel_desk.clone_path()
    try:
        if args.command == "manifest":
            text = json.dumps(tasks.manifest(), indent=2, sort_keys=True) + "\n"
            tasks.MANIFEST.write_text(text, encoding="utf-8")
            return 0
        if args.command == "parcel-desk":
            parcel_desk.fetch(path)
            print(path)
            return 0
        found = sorted(toml.parent for toml in Path("tasks").glob("*/task.toml"))
        return _qualify(args.tasks or found, path)
    except (parcel_desk.PinError, OSError, ValueError) as error:
        print(f"twinseed: {error}", file=sys.stderr)
        return 1


def _qualify(directories: list[Path], clone: Path) -> int:
    parcel_desk.verify(clone)
    if not directories:
        print("No tasks to qualify.")
        return 0
    image = grader.build_image(clone)
    print(f"Grader image {image.id} ({image.architecture})")
    import subprocess  # TEMPORARY DIAGNOSTIC, reverted before merge

    for command in (
        ["docker", "version", "--format", "{{json .Server}}"],
        ["docker", "image", "inspect", "--format", "{{json .RootFS.Layers}}", image.id],
        ["docker", "history", "--no-trunc", "--format", "{{.ID}} {{.Size}} {{.CreatedBy}}", image.id],
        ["docker", "run", "--rm", "--network", "none", "--entrypoint", "sh", image.id, "-c",
         "find /usr /root /tmp /var /etc -xdev \\( -type f -o -type l \\) 2>/dev/null | sort | while read f; do"
         " if [ -L \"$f\" ]; then echo \"L $(readlink \"$f\") $f\"; else echo \"$(sha256sum < \"$f\" | cut -c1-16) $(stat -c %h.%a.%s \"$f\") $f\"; fi; done"],
    ):
        result = subprocess.run(command, capture_output=True, text=True, timeout=600)
        for line in (result.stdout + result.stderr).splitlines():
            print(f"DIAG {line}")
    unqualified = 0
    for directory in directories:
        record = qualification.qualify(tasks.load(directory), clone=clone, image=image)
        if record.qualified:
            print(f"{record.task}: qualified")
        else:
            unqualified += 1
            step = record.steps[-1]
            print(f"{record.task}: NOT qualified: {step.name} should {step.expected},")
            print(f"  but was {step.outcome}: {step.reason} {step.cases}")
    return 1 if unqualified else 0


if __name__ == "__main__":
    raise SystemExit(main())
