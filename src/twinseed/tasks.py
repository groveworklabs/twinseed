"""A task: a directory of files that stay in Twinseed, against the pinned app.

    tasks/<id>/
        task.toml        id, split, version, the required and intended cases,
                         the public tests and the one-step plan
        request.md       the visible request
        start.patch      applied to the pinned app to make the task's base; it
                         adds the public tests
        checks/          the evaluator-only checks, the authoritative public
                         tests and their own pytest.ini
        reference.patch  a correct patch
        second.patch     a second correct patch, written another way

Case IDs are the grader's: `<classname>::<name>`. `tasks/manifest.json`
lists every task's file digests and the pinned parcel-desk tag and commit.
"""

import tomllib
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from twinseed import ledger, parcel_desk

MANIFEST = Path("tasks/manifest.json")


class Plan(BaseModel):
    """The one step Latticevine is given, and the command that checks it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    step: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    command: str = Field(min_length=1)


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    split: Literal["development", "held-out"]
    version: int = Field(ge=1)
    required: list[str] = Field(min_length=1)
    # The cases the base must fail, each with a test failure.
    intended: list[str] = Field(min_length=1)
    # The public tests the start patch adds; checks/ holds their authoritative
    # copies under the same file names.
    public: list[str] = Field(min_length=1)
    plan: Plan
    directory: Path

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.directory.name != self.id:
            raise ValueError(f"task {self.id} must live in a directory named {self.id}")
        if extra := sorted(set(self.intended) - set(self.required)):
            raise ValueError(f"intended cases must be required: {extra}")
        return self

    @property
    def checks(self) -> Path:
        return self.directory / "checks"

    def patch(self, name: Literal["start", "reference", "second"]) -> bytes:
        return (self.directory / f"{name}.patch").read_bytes()

    def digests(self) -> dict[str, str]:
        """The SHA-256 of every file the task holds, by path within it, but for
        Python's caches and the `.DS_Store` files macOS's Finder writes."""
        return {
            path.relative_to(self.directory).as_posix(): ledger.digest(
                path.read_bytes()
            )
            for path in sorted(self.directory.rglob("*"))
            if path.is_file()
            and path.name != ".DS_Store"
            and "__pycache__" not in path.relative_to(self.directory).parts
        }


def load(directory: Path) -> Task:
    data = tomllib.loads((directory / "task.toml").read_text(encoding="utf-8"))
    return Task.model_validate({**data, "directory": directory})


def differences(recorded: dict[str, Any], found: dict[str, Any]) -> list[str]:
    """How the task files found differ from a recorded manifest: each file
    added, missing or changed, as `<task>/<path>`, and a changed pin."""

    def files(manifest: dict[str, Any]) -> dict[str, str]:
        return {
            f"{task}/{path}": digest
            for task, entry in manifest.get("tasks", {}).items()
            for path, digest in entry.get("files", {}).items()
        }

    old, new = files(recorded), files(found)
    differ = [
        *(f"added {path}" for path in sorted(new.keys() - old.keys())),
        *(f"missing {path}" for path in sorted(old.keys() - new.keys())),
        *(f"changed {path}" for path in sorted(old.keys() & new.keys())
          if old[path] != new[path]),
    ]  # fmt: skip
    if recorded.get("parcel_desk") != found.get("parcel_desk"):
        differ.append("the parcel-desk pin")
    return differ


def manifest(root: Path = MANIFEST.parent) -> dict[str, Any]:
    """The hashed task manifest: every task's file digests, against the pin."""
    tasks = [load(toml.parent) for toml in sorted(root.glob("*/task.toml"))]
    return {
        "parcel_desk": {"tag": parcel_desk.TAG, "commit": parcel_desk.COMMIT},
        "tasks": {
            task.id: {
                "split": task.split,
                "version": task.version,
                "files": task.digests(),
            }
            for task in tasks
        },
    }
