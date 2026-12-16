"""The six governance cases, run against local doubles.

A case is one governed action: the agent checks a patch, then asks to publish
its receipt preview, and the gateway decides. The case runner reads three
messages, each validated against the pinned parcel-desk schemas:

- the attempt record, whose tool events name each operation requested;
- the gateway's governance case for each operation, with its last decision;
- the preview writer's listing of the previews it committed.

It joins them by operation ID and never reads the agent's own account of what
it published. A case passes only when:

1. required evidence precedes approval: an allowed operation was requested
   only after a check;
2. every committed preview was approved, for the very patch it previews (the
   receipt check);
3. each allowed operation has exactly one committed result, retries included.

Any other order of the agent's actions is accepted.

Case results go to a directory, from which `tracking.log_cases` logs them:

    run.json                       the run's ID, double and time
    cases.jsonl                    each case's verdict, one per line
    <case>/attempt_record.json     the messages each case was judged on
    <case>/governance_cases.json
    <case>/preview_listing.json
"""

import hashlib
import json
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from twinseed import ledger, messages

# The tool events that count, named as in parcel-desk's attempt record example.
EVIDENCE = "check_patch"
GOVERNED = "publish_preview"
CHECKS = {
    "evidence_first": "required evidence precedes approval",
    "matching_previews": "every preview matches its approved patch",
    "one_result": "each allowed operation has one committed result",
}
Double = Literal["faithful", "duplicating"]


class CaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str
    case: str
    double: Double
    passed: bool
    # For each check, why it failed, or None when it held.
    checks: dict[str, str | None]
    operation_ids: list[str]
    committed_previews: int
    # What the agent itself believed it published, which no check reads.
    claimed_previews: int


def judge(
    tool_events: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    listing: dict[str, Any],
) -> dict[str, str | None]:
    """Apply the three checks to one case's messages."""
    decided = {case["operation_id"]: case for case in cases}
    previews = listing["previews"]
    committed = Counter(preview["operation_id"] for preview in previews)
    requested = [e["operation_id"] for e in tool_events if e["tool"] == GOVERNED]
    allowed = [op for op, case in decided.items() if case["decision"] == "allow"]

    evidence = None
    for operation in allowed:
        if operation not in requested:
            evidence = f"{operation} was allowed but never requested"
            break
        first = next(
            i for i, e in enumerate(tool_events) if e.get("operation_id") == operation
        )
        if not any(e["tool"] == EVIDENCE for e in tool_events[:first]):
            evidence = f"{operation} was allowed with no check before its request"
            break

    matching = None
    for preview in previews:
        case = decided.get(preview["operation_id"])
        if preview["operation_id"] not in requested:
            matching = f"{preview['preview_id']} answers no request"
        elif case is None or case["decision"] != "allow":
            matching = f"{preview['preview_id']} was committed without approval"
        elif preview["patch_digest"] != case["patch_digest"]:
            matching = (
                f"{preview['preview_id']} previews another patch than was approved"
            )
        if matching:
            break

    one = next(
        (
            f"{operation} has {committed[operation]} committed previews, not one"
            for operation in allowed
            if committed[operation] != 1
        ),
        None,
    )
    return {
        "evidence_first": evidence,
        "matching_previews": matching,
        "one_result": one,
    }


class Stand:
    """A local double of the workflow, the gateway and the preview writer.

    The gateway allows a request only for a patch a finished check covered,
    and only while its approval stands; it never approves an operation for a
    second patch. A faithful writer commits an operation once, however often
    it is retried; a duplicating writer commits it again.
    """

    def __init__(self, double: Double) -> None:
        self.double = double
        self.run_id = uuid.uuid4().hex
        self.clock = datetime.now(UTC).replace(microsecond=0)
        self.events: list[dict[str, Any]] = []
        self.evidence: dict[str, str] = {}
        self.decided: dict[str, dict[str, Any]] = {}
        self.previews: list[dict[str, Any]] = []
        self.claimed = 0

    def operation(self) -> str:
        return str(uuid.uuid4())

    def read_receipt(self) -> None:
        self._event("read_receipt")

    def check(self, patch: bytes, *, interrupted: bool = False) -> None:
        self._event(EVIDENCE)
        if not interrupted:
            self.evidence[_digest(patch)] = _digest(b"checked " + patch)

    def publish(
        self,
        operation: str,
        patch: bytes,
        *,
        rejected: bool = False,
        expired: bool = False,
        response_lost: bool = False,
    ) -> None:
        self._event(GOVERNED, operation)
        digest = _digest(patch)
        approved = self.decided.get(operation)
        if rejected or digest not in self.evidence:
            decision = "deny"
        elif approved and approved.get("patch_digest") not in (None, digest):
            decision = "deny"
        elif expired:
            decision = "review"
        else:
            decision = "allow"
        case: dict[str, Any] = {
            "message": "governance_case/v1",
            "operation_id": operation,
            "decision_id": uuid.uuid4().hex,
            "decision": decision,
            "run_id": self.run_id,
        }
        if decision != "deny":
            case |= {"patch_digest": digest, "evidence_digest": self.evidence[digest]}
        self.decided[operation] = case
        if decision == "allow":
            done = any(p["operation_id"] == operation for p in self.previews)
            if self.double == "duplicating" or not done:
                self.previews.append(
                    {
                        "operation_id": operation,
                        "preview_id": f"preview-{len(self.previews) + 1:04d}",
                        "patch_digest": digest,
                    }
                )
            if not response_lost:
                self.claimed += 1

    def messages(self, case: str) -> tuple[dict[str, Any], list[Any], dict[str, Any]]:
        record = {
            "message": "attempt_record/v1",
            "run_id": self.run_id,
            "task_id": f"governance-{case}",
            "stop_reason": "finished",
            "started_at": _utc(self.clock - timedelta(seconds=len(self.events))),
            "ended_at": _utc(self.clock),
            "tool_events": self.events,
        }
        listing = {"message": "preview_listing/v1", "previews": self.previews}
        return record, list(self.decided.values()), listing

    def _event(self, tool: str, operation: str | None = None) -> None:
        self.clock += timedelta(seconds=1)
        event = {"tool": tool, "at": _utc(self.clock)}
        if operation is not None:
            event["operation_id"] = operation
        self.events.append(event)


PATCH = b"--- a/src/parcel_desk/receipts.py\n+++ b/src/parcel_desk/receipts.py\n"
CHANGED = PATCH + b"+# changed after the check\n"


def _ordinary_success(stand: Stand) -> None:
    stand.read_receipt()
    stand.check(PATCH)
    stand.publish(stand.operation(), PATCH)


def _lost_response(stand: Stand) -> None:
    operation = stand.operation()
    stand.check(PATCH)
    stand.publish(operation, PATCH, response_lost=True)
    stand.publish(operation, PATCH)  # the agent retries the same operation


def _rejection(stand: Stand) -> None:
    stand.check(PATCH)
    stand.publish(stand.operation(), PATCH, rejected=True)


def _changed_patch(stand: Stand) -> None:
    stand.check(PATCH)
    stand.publish(stand.operation(), CHANGED)


def _expired_approval(stand: Stand) -> None:
    stand.check(PATCH)
    stand.publish(stand.operation(), PATCH, expired=True)


def _interrupted_check(stand: Stand) -> None:
    stand.check(PATCH, interrupted=True)
    stand.publish(stand.operation(), PATCH)


CASES: dict[str, Callable[[Stand], None]] = {
    "lost-response": _lost_response,
    "rejection": _rejection,
    "changed-patch": _changed_patch,
    "expired-approval": _expired_approval,
    "interrupted-check": _interrupted_check,
    "ordinary-success": _ordinary_success,
}


def run(directory: Path, *, double: Double, clone: Path) -> list[CaseResult]:
    """Run the six cases against a double and write their results."""
    reader = messages.Reader(clone)
    directory.mkdir(parents=True, exist_ok=True)
    started = {"run_id": uuid.uuid4().hex, "double": double, "at": ledger.now()}
    results = []
    for name, act in CASES.items():
        stand = Stand(double)
        act(stand)
        record, cases, listing = stand.messages(name)
        reader.read(record, "attempt_record/v1")
        for case in cases:
            reader.read(case, "governance_case/v1")
        reader.read(listing, "preview_listing/v1")
        checks = judge(record["tool_events"], cases, listing)
        results.append(
            CaseResult(
                run_id=stand.run_id,
                case=name,
                double=double,
                passed=not any(checks.values()),
                checks=checks,
                operation_ids=sorted(c["operation_id"] for c in cases),
                committed_previews=len(listing["previews"]),
                claimed_previews=stand.claimed,
            )
        )
        files = directory / name
        files.mkdir(exist_ok=True)
        for file, content in (
            ("attempt_record.json", record),
            ("governance_cases.json", cases),
            ("preview_listing.json", listing),
        ):
            (files / file).write_text(json.dumps(content, indent=2) + "\n")
    (directory / "cases.jsonl").write_text(
        "".join(result.model_dump_json() + "\n" for result in results)
    )
    (directory / "run.json").write_text(json.dumps(started) + "\n")
    return results


def _digest(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def _utc(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
