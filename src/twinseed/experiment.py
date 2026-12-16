"""The experiment manifest: one comparison of two variants of the harness, A and
B, that differ in exactly one declared field, and every pinned input it uses.

    study = "scripted-demo"
    mode = "scripted"                        # scripted, recorded or live
    difference = "failed_check_setting"      # the one field A and B differ in
    split = "development"                    # the tasks it runs
    repetitions = 1                          # pairs per task

    [inputs]                                 # each pinned input, by digest
    parcel_desk_commit = "135e4a7…"
    task_manifest = "sha256:…"               # of tasks/manifest.json
    grader_image = { arm64 = "sha256:…", amd64 = "sha256:…" }
    model_file = "sha256:…"                  # live only

    [config]                                 # every setting, shared by A and B
    latticevine_revision = "…"               # live only
    failed_check_setting = "head-of-log/v1"
    model = "…"                              # live only
    context_window = 32768
    max_output_tokens = 4096
    tool_call_cap = 20
    time_cap_seconds = 600
    [config.sampling]
    temperature = 0.7
    top_p = 0.8
    top_k = 20
    min_p = 0.0
    repeat_penalty = 1.05

    [variants.a]                             # settings that replace the shared ones
    [variants.b]
    failed_check_setting = "focused-assertion/v1"

Each variant resolves to the shared settings with its own on top. A
comparison is refused unless A and B then differ in exactly the declared
field, which is a harness setting: every model budget and cap is the same for
both. Drivers read their settings only from the resolved variants.
"""

import json
import tomllib
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from twinseed import ledger, parcel_desk, tasks
from twinseed.grader import GraderImage
from twinseed.workspace import git

COMMIT = r"^[0-9a-f]{40}$"
DIGEST = r"^sha256:[0-9a-f]{64}$"

Mode = Literal["scripted", "recorded", "live"]
# Only a harness setting may differ. The model, its budgets and the caps never do.
Declared = Literal["latticevine_revision", "failed_check_setting"]


class ManifestError(Exception):
    """The comparison is refused: its manifest, or an input it pins, is wrong."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Sampling(_Strict):
    temperature: float = Field(ge=0)
    top_p: float = Field(gt=0, le=1)
    top_k: int = Field(ge=0)
    min_p: float = Field(ge=0, le=1)
    repeat_penalty: float = Field(gt=0)


class Variant(_Strict):
    """Everything one side of the comparison runs with."""

    # Absent only when no workflow harness or model runs, as with scripted
    # attempts; a live comparison needs both.
    latticevine_revision: str | None = Field(default=None, pattern=COMMIT)
    failed_check_setting: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*/v[0-9]+$")
    model: str | None = Field(default=None, min_length=1)
    context_window: int = Field(gt=0)
    max_output_tokens: int = Field(gt=0)
    sampling: Sampling
    tool_call_cap: int = Field(gt=0)
    time_cap_seconds: int = Field(gt=0)


class Inputs(_Strict):
    parcel_desk_commit: str = Field(pattern=COMMIT)
    task_manifest: str = Field(pattern=DIGEST)
    # The grader image's ID on each CPU architecture it was built and qualified on.
    grader_image: dict[
        Annotated[str, Field(pattern=r"^(amd64|arm64)$")],
        Annotated[str, Field(pattern=DIGEST)],
    ] = Field(min_length=1)
    model_file: str | None = Field(default=None, pattern=DIGEST)


class Manifest(_Strict):
    study: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    mode: Mode
    difference: Declared
    split: Literal["development", "held-out"]
    repetitions: int = Field(ge=1)
    inputs: Inputs
    a: Variant
    b: Variant

    @model_validator(mode="before")
    @classmethod
    def _resolve(cls, data: Any) -> Any:
        """Each variant is the shared [config] with its own settings on top."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        config = data.pop("config", None)
        variants = data.pop("variants", None)
        if not isinstance(config, dict) or not isinstance(variants, dict):
            raise ValueError("a manifest needs [config], [variants.a] and [variants.b]")
        if sorted(variants) != ["a", "b"]:
            raise ValueError(f"the variants must be a and b, not {sorted(variants)}")
        return data | {name: _merge(config, variants[name]) for name in ("a", "b")}

    @model_validator(mode="after")
    def _one_difference(self) -> Self:
        a, b = _flat(self.a.model_dump()), _flat(self.b.model_dump())
        differ = sorted(field for field in a if a[field] != b[field])
        if not differ:
            raise ValueError(f"A and B do not differ in {self.difference}")
        if differ != [self.difference]:
            raise ValueError(
                f"A and B may differ only in {self.difference},"
                f" but they differ in {_names(differ)}"
            )
        live = [
            self.a.latticevine_revision,
            self.b.latticevine_revision,
            self.a.model,
            self.b.model,
            self.inputs.model_file,
        ]
        if self.mode == "live" and None in live:
            raise ValueError(
                "a live comparison needs latticevine_revision and model in both"
                " variants, and the model file's digest in [inputs]"
            )
        return self


class Difference(_Strict):
    field: Declared
    a: str | None
    b: str | None


class CheckedInputs(_Strict):
    parcel_desk_tag: str
    parcel_desk_commit: str
    task_manifest: str
    # Where the task manifest is in Twinseed's Git repository, and the commit
    # that holds it as it is: absent when none does.
    task_manifest_path: str
    task_manifest_commit: str | None
    grader_image: str
    architecture: str
    # Present only when the comparison runs Latticevine and the model.
    latticevine_revisions: list[str] | None
    model_file: str | None


class ComparisonStarted(ledger.Event):
    """A comparison's first ledger event, written before any attempt runs."""

    event: Literal["comparison_started"] = "comparison_started"
    # Twinseed's own ID for the comparison, the key of its MLflow run.
    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    study: str
    mode: Mode
    split: Literal["development", "held-out"]
    repetitions: int
    # The tasks it schedules, in order: with the repetitions, its every slot.
    tasks: list[str] = Field(min_length=1)
    manifest_digest: str = Field(pattern=DIGEST)
    difference: Difference
    variants: dict[Literal["a", "b"], Variant]
    inputs: CheckedInputs


def load(text: bytes) -> Manifest:
    try:
        return Manifest.model_validate(tomllib.loads(text.decode("utf-8")))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ManifestError(f"the manifest is not TOML: {error}") from error
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, problem['loc'])) or 'manifest'}:"
            f" {problem['msg'].removeprefix('Value error, ')}"
            for problem in error.errors()
        ]
        raise ManifestError("; ".join(problems)) from error


def check_inputs(
    manifest: Manifest,
    *,
    clone: Path,
    image: GraderImage,
    latticevine: Path | None = None,
    model_file: Path | None = None,
    task_root: Path = tasks.MANIFEST.parent,
) -> CheckedInputs:
    """Check every pinned input the comparison uses against its recorded digest.

    Latticevine and the model file are inputs only of a live comparison.
    """
    pinned = manifest.inputs
    if pinned.parcel_desk_commit != parcel_desk.COMMIT:
        raise ManifestError(
            f"the manifest pins parcel-desk {pinned.parcel_desk_commit},"
            f" but Twinseed pins {parcel_desk.TAG} ({parcel_desk.COMMIT})"
        )
    parcel_desk.verify(clone)

    index = (task_root / "manifest.json").read_bytes()
    if (found := ledger.digest(index)) != pinned.task_manifest:
        raise ManifestError(
            f"the task manifest is {found}, not the recorded {pinned.task_manifest}"
        )
    recorded, found_tasks = json.loads(index), tasks.manifest(task_root)
    if recorded != found_tasks:
        raise ManifestError(
            f"the task files differ from {task_root / 'manifest.json'}: "
            + (
                "; ".join(tasks.differences(recorded, found_tasks))
                or "a split or version"
            )
        )
    index_path, index_commit = _committed(task_root / "manifest.json")

    recorded = pinned.grader_image.get(image.architecture)
    if recorded != image.id:
        raise ManifestError(
            f"the grader image on {image.architecture} is {image.id},"
            f" not the recorded {recorded or 'nothing'}"
        )

    revisions = None
    if manifest.mode == "live":
        if latticevine is None or model_file is None:
            raise ManifestError(
                "a live comparison needs the Latticevine clone and the model file"
            )
        revisions = sorted(
            {str(manifest.a.latticevine_revision), str(manifest.b.latticevine_revision)}
        )
        for revision in revisions:
            try:
                git("-C", latticevine, "cat-file", "-e", f"{revision}^{{commit}}")
            except RuntimeError as error:
                raise ManifestError(
                    f"the Latticevine clone at {latticevine} does not hold {revision}"
                ) from error
        with model_file.open("rb") as file:
            found = ledger.digest(file)
        if found != pinned.model_file:
            raise ManifestError(
                f"the model file {model_file} is {found},"
                f" not the recorded {pinned.model_file}"
            )

    return CheckedInputs(
        parcel_desk_tag=parcel_desk.TAG,
        parcel_desk_commit=pinned.parcel_desk_commit,
        task_manifest=pinned.task_manifest,
        task_manifest_path=index_path,
        task_manifest_commit=index_commit,
        grader_image=image.id,
        architecture=image.architecture,
        latticevine_revisions=revisions,
        model_file=pinned.model_file if manifest.mode == "live" else None,
    )


def start(
    path: Path,
    *,
    ledger_path: Path,
    clone: Path,
    image: GraderImage,
    tasks: list[str],
    latticevine: Path | None = None,
    model_file: Path | None = None,
    task_root: Path = tasks.MANIFEST.parent,
) -> ComparisonStarted:
    """Open a comparison: check its manifest and every pinned input, then write
    the resolved difference and the input digests as its first ledger event.

    A refused comparison raises ManifestError, or PinError when the parcel-desk
    clone is not the pinned one, and writes nothing.
    """
    text = path.read_bytes()
    manifest = load(text)
    inputs = check_inputs(
        manifest,
        clone=clone,
        image=image,
        latticevine=latticevine,
        model_file=model_file,
        task_root=task_root,
    )
    field = manifest.difference
    event = ComparisonStarted(
        study=manifest.study,
        mode=manifest.mode,
        split=manifest.split,
        repetitions=manifest.repetitions,
        tasks=tasks,
        manifest_digest=ledger.digest(text),
        difference=Difference(
            field=field, a=getattr(manifest.a, field), b=getattr(manifest.b, field)
        ),
        variants={"a": manifest.a, "b": manifest.b},
        inputs=inputs,
    )
    ledger.append(ledger_path, event)
    return event


def _committed(path: Path) -> tuple[str, str | None]:
    """A file's path within its Git repository, and the commit at HEAD if that
    commit holds the file as it is now."""
    try:
        top = Path(
            git("-C", path.parent, "rev-parse", "--show-toplevel").decode().strip()
        )
        relative = path.resolve().relative_to(top.resolve()).as_posix()
        commit = git("-C", top, "rev-parse", "HEAD").decode().strip()
        held = git("-C", top, "show", f"{commit}:{relative}")
    except (RuntimeError, ValueError):
        return path.as_posix(), None
    return relative, commit if held == path.read_bytes() else None


def _merge(shared: dict[str, Any], own: Any) -> Any:
    if not isinstance(own, dict):
        return own
    merged = dict(shared)
    for key, value in own.items():
        below = merged.get(key)
        merged[key] = _merge(below, value) if isinstance(below, dict) else value
    return merged


def _flat(settings: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in settings.items():
        if isinstance(value, dict):
            flat |= _flat(value, f"{prefix}{key}.")
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def _names(fields: list[str]) -> str:
    return (
        fields[0] if len(fields) == 1 else f"{', '.join(fields[:-1])} and {fields[-1]}"
    )
