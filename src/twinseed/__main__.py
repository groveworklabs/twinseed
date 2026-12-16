"""The twinseed command line."""

import argparse
import json
import sys
from pathlib import Path

from twinseed import (
    archive,
    experiment,
    governance,
    grader,
    ledger,
    parcel_desk,
    protocol,
    qualification,
    report,
    study,
    tasks,
    tracking,
)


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
    run = commands.add_parser(
        "run", help="run a study from its experiment manifest, or resume it"
    )
    run.add_argument("manifest", type=Path, metavar="experiment-manifest")
    run.add_argument(
        "--directory",
        type=Path,
        help=f"the study's directory; {study.STUDIES}/<study> by default",
    )
    track = commands.add_parser(
        "log", help="log a study's ledger to MLflow; safe to run again"
    )
    track.add_argument("directory", type=Path, metavar="study-directory")
    track.add_argument(
        "--store",
        type=Path,
        default=tracking.STORE,
        help=f"the MLflow store's directory; {tracking.STORE} by default",
    )
    reported = commands.add_parser(
        "report",
        help="export a logged study from MLflow and write its HTML report,"
        " checked against the ledger",
    )
    reported.add_argument("directory", type=Path, metavar="study-directory")
    reported.add_argument(
        "--store",
        type=Path,
        default=tracking.STORE,
        help=f"the MLflow store's directory; {tracking.STORE} by default",
    )
    reported.add_argument(
        "--protocol",
        type=Path,
        help="the protocol whose rule gives the verdict; none gives no verdict",
    )
    reported.add_argument(
        "--out", type=Path, help="where to write; <study-directory>/export by default"
    )
    archived = commands.add_parser(
        "archive",
        help="write a reported study's sanitised ledger and export as one archive",
    )
    archived.add_argument("directory", type=Path, metavar="study-directory")
    archived.add_argument(
        "--store",
        type=Path,
        default=tracking.STORE,
        help=f"the MLflow store's directory; {tracking.STORE} by default",
    )
    archived.add_argument(
        "--protocol", type=Path, help="the protocol to publish with it, if any"
    )
    archived.add_argument(
        "--out",
        type=Path,
        help="the archive's path; <study-directory>/<study>-archive.tar.gz by default",
    )
    rebuilt = commands.add_parser(
        "rebuild",
        help="rebuild an archive's report from its export, offline, checked"
        " against its ledger",
    )
    rebuilt.add_argument("archive", type=Path)
    rebuilt.add_argument(
        "--out", type=Path, help="where to unpack it; ./<archive name> by default"
    )
    cases = commands.add_parser(
        "cases",
        help="run the six governance cases against a local double and log them",
    )
    cases.add_argument(
        "--double",
        choices=["faithful", "duplicating"],
        default="faithful",
        help="the duplicating double commits a retried operation twice",
    )
    cases.add_argument(
        "--directory", type=Path, help="where to write; .twinseed/cases/<double>"
    )
    cases.add_argument(
        "--store",
        type=Path,
        default=tracking.STORE,
        help=f"the MLflow store's directory; {tracking.STORE} by default",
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
        if args.command == "log":
            logged = tracking.log(args.directory, args.store)
            print(f"Logged {logged} runs to {args.store}.")
            return 0
        if args.command == "cases":
            return _cases(args.double, args.directory, args.store, path)
        if args.command == "report":
            return _report(args.directory, args.store, args.out, args.protocol)
        if args.command == "archive":
            written = archive.write(
                args.directory, store=args.store, clone=path,
                protocol=args.protocol, out=args.out,
            )  # fmt: skip
            print(f"The archive is {written}.")
            return 0
        if args.command == "rebuild":
            stem = args.archive.name.removesuffix(".tar.gz")
            _summarise(*archive.rebuild(args.archive, args.out or Path(stem)))
            return 0
        if args.command == "run":
            return _run(args.manifest, args.directory, path)
        if args.command == "parcel-desk":
            parcel_desk.fetch(path)
            print(path)
            return 0
        found = sorted(toml.parent for toml in Path("tasks").glob("*/task.toml"))
        return _qualify(args.tasks or found, path)
    except (
        parcel_desk.PinError,
        experiment.ManifestError,
        study.StudyError,
        tracking.TrackingError,
        report.ReportError,
        protocol.ProtocolError,
        archive.ArchiveError,
        OSError,
        ValueError,
    ) as error:
        print(f"twinseed: {error}", file=sys.stderr)
        return 1


def _run(manifest_path: Path, directory: Path | None, clone: Path) -> int:
    manifest = experiment.load(manifest_path.read_bytes())
    directory = directory or study.STUDIES / manifest.study
    image = grader.build_image(clone)
    print(f"Grader image {image.id} ({image.architecture})")
    study.run(manifest_path, directory, clone=clone, image=image)

    found = study.outcomes(directory)
    print(f"{'task':<24} {'rep':>3}  A     B")
    for (task, repetition), passed in sorted(found.items()):
        a, b = (_verdict(passed.get(variant)) for variant in ("a", "b"))
        print(f"{task:<24} {repetition:>3}  {a:<5} {b}")
    # Only a pair with both sides scored counts; an incomplete one is withheld.
    complete = [passed for passed in found.values() if len(passed) == 2]
    for variant in ("a", "b"):
        passes = sum(passed[variant] for passed in complete)
        print(f"{variant.upper()} passed {passes} of {len(complete)}.")
    _inconclusive(len(found) - len(complete), len(found))
    print(f"The ledger is {directory / 'ledger.jsonl'}.")
    return 0


def _cases(
    double: governance.Double, directory: Path | None, store: Path, clone: Path
) -> int:
    directory = directory or Path(".twinseed/cases") / double
    results = governance.run(directory, double=double, clone=clone)
    tracking.log_cases(directory, store)
    for result in results:
        problems = [problem for problem in result.checks.values() if problem]
        verdict = "pass" if result.passed else f"FAIL: {'; '.join(problems)}"
        print(f"{result.case:<20} {verdict}")
    failed = sum(not result.passed for result in results)
    passed = len(results) - failed
    print(f"{passed} of {len(results)} cases passed on the {double} double.")
    return 1 if failed else 0


def _report(
    directory: Path, store: Path, out: Path | None, rules_path: Path | None
) -> int:
    log = directory / "ledger.jsonl"
    opened = [
        event
        for event in ledger.read(log, repair=False)
        if event["event"] == "comparison_started"
    ]
    if len(opened) != 1:
        raise report.ReportError(f"{log} holds {len(opened)} comparisons, not one")
    out = out or directory / "export"
    study, comparison = opened[0]["study"], opened[0]["run_id"]
    tracking.export(store, study, comparison, out)
    text = rules_path.read_bytes() if rules_path else None
    built, decision, rules = protocol.analyse(out, log, text)
    if decision and rules:
        summary = protocol.summary(decision, built, rules)
        tracking.log_verdict(store, study, comparison, summary)
    html = out / "report.html"
    html.write_text(report.render(built, decision), encoding="utf-8")
    _summarise(built, decision, html)
    return 0


def _summarise(
    built: report.Report, decision: protocol.Decision | None, html: Path
) -> None:
    for variant in ("a", "b"):
        passed, scored = built.totals[variant]
        print(f"{variant.upper()} passed {passed} of {scored}.")
    _inconclusive(len(built.incomplete), len(built.pairs))
    if decision:
        print(f"Verdict: {decision.verdict}.")
        for reason in decision.reasons:
            print(f"  {reason[:1].upper()}{reason[1:]}.")
    print(f"The report is {html}.")


def _inconclusive(incomplete: int, pairs: int) -> None:
    if incomplete:
        print(f"Inconclusive: {incomplete} of {pairs} pairs incomplete, and withheld.")


def _verdict(passed: bool | None) -> str:
    return {True: "pass", False: "fail", None: "none"}[passed]


def _qualify(directories: list[Path], clone: Path) -> int:
    parcel_desk.verify(clone)
    if not directories:
        print("No tasks to qualify.")
        return 0
    image = grader.build_image(clone)
    print(f"Grader image {image.id} ({image.architecture})")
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
