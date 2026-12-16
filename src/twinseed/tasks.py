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

import hashlib
import tomllib
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from twinseed import parcel_desk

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
        """The SHA-256 of every file the task holds, by path within it."""
        return {
            path.relative_to(self.directory).as_posix(): "sha256:"
            + hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(self.directory.rglob("*"))
            if path.is_file()
            and "__pycache__" not in path.relative_to(self.directory).parts
        }


def load(directory: Path) -> Task:
    data = tomllib.loads((directory / "task.toml").read_text(encoding="utf-8"))
    return Task.model_validate({**data, "directory": directory})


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
