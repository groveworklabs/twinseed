import hashlib
import json
import shutil
from pathlib import Path

import pytest

from twinseed import parcel_desk, tasks
from twinseed.experiment import ManifestError, load, start
from twinseed.grader import GraderImage
from twinseed.workspace import git

CLONE = parcel_desk.clone_path()
TASK_MANIFEST = "sha256:" + hashlib.sha256(tasks.MANIFEST.read_bytes()).hexdigest()
# The checks compare image IDs only, so no image needs building here.
IMAGE = GraderImage("sha256:" + "a" * 64, "arm64")
OTHER = "sha256:" + "b" * 64
DECLARED = 'failed_check_setting = "focused-assertion/v1"'
# The commit holding the task manifest as it is, if HEAD does.
HEAD = git("rev-parse", "HEAD").decode().strip()
HELD_AT = (
    HEAD
    if git("show", f"{HEAD}:tasks/manifest.json") == tasks.MANIFEST.read_bytes()
    else None
)


def manifest(*, mode: str = "scripted", difference: str = "failed_check_setting",
             config: str = "", b: str = DECLARED, inputs: str = "") -> str:  # fmt: skip
    return f"""
study = "pilot"
mode = "{mode}"
difference = "{difference}"
split = "development"
repetitions = 1

[inputs]
parcel_desk_commit = "{parcel_desk.COMMIT}"
task_manifest = "{TASK_MANIFEST}"
grader_image = {{ {IMAGE.architecture} = "{IMAGE.id}", amd64 = "{OTHER}" }}
{inputs}

[config]
failed_check_setting = "full-output/v1"
context_window = 32768
max_output_tokens = 4096
tool_call_cap = 20
time_cap_seconds = 600
{config}

[config.sampling]
temperature = 0.7
top_p = 0.8
top_k = 20
min_p = 0.0
repeat_penalty = 1.05

[variants.a]

[variants.b]
{b}
"""


def refusal(text: str) -> str:
    with pytest.raises(ManifestError) as refused:
        load(text.encode())
    return str(refused.value)


def test_each_variant_is_the_shared_settings_with_its_own_on_top() -> None:
    loaded = load(manifest().encode())

    assert loaded.a.failed_check_setting == "full-output/v1"
    assert loaded.b.failed_check_setting == "focused-assertion/v1"
    assert loaded.a.model_dump(exclude={"failed_check_setting"}) == (
        loaded.b.model_dump(exclude={"failed_check_setting"})
    )
    assert loaded.b.context_window == 32768
    assert loaded.b.sampling.top_k == 20


def test_variants_that_differ_in_two_fields_are_refused_naming_both() -> None:
    message = refusal(manifest(b=f"{DECLARED}\ncontext_window = 16384"))

    assert (
        "A and B may differ only in failed_check_setting,"
        " but they differ in context_window and failed_check_setting"
    ) in message


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ("context_window = 16384", "context_window"),
        ("max_output_tokens = 8192", "max_output_tokens"),
        ("tool_call_cap = 21", "tool_call_cap"),
        ("time_cap_seconds = 601", "time_cap_seconds"),
        ("[variants.b.sampling]\ntemperature = 0.2", "sampling.temperature"),
        ("[variants.b.sampling]\ntop_k = 40", "sampling.top_k"),
        ('model = "another-model"', "model"),
    ],
)
def test_every_budget_cap_and_the_model_must_be_the_same(
    override: str, field: str
) -> None:
    message = refusal(manifest(b=f"{DECLARED}\n{override}"))

    both = " and ".join(sorted([field, "failed_check_setting"]))
    assert f"they differ in {both}" in message


def test_only_a_harness_setting_can_be_the_declared_difference() -> None:
    message = refusal(manifest(difference="context_window", b="context_window = 1"))

    assert "difference:" in message
    assert "failed_check_setting" in message


def test_variants_that_do_not_differ_are_refused() -> None:
    assert "A and B do not differ in failed_check_setting" in refusal(manifest(b=""))


def test_a_setting_the_manifest_does_not_define_is_refused() -> None:
    assert "a.context_windw" in refusal(manifest(config="context_windw = 1"))
    assert "must be a and b" in refusal(manifest() + "\n[variants.c]\n")


def test_a_live_comparison_must_name_the_harness_revision_and_model() -> None:
    assert "a live comparison needs" in refusal(manifest(mode="live"))


def test_starting_writes_the_difference_and_input_digests_first(
    tmp_path: Path,
) -> None:
    path = tmp_path / "manifest.toml"
    path.write_text(manifest())
    log = tmp_path / "ledger.jsonl"

    event = start(path, ledger_path=log, clone=CLONE, image=IMAGE, tasks=["one"])

    [line] = log.read_text().splitlines()
    written = json.loads(line)
    assert written == json.loads(event.model_dump_json())
    assert written["format"] == "twinseed-ledger/v1"
    assert written["event"] == "comparison_started"
    assert written["manifest_digest"] == (
        "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    )
    assert written["difference"] == {
        "field": "failed_check_setting",
        "a": "full-output/v1",
        "b": "focused-assertion/v1",
    }
    assert written["variants"]["b"]["context_window"] == 32768
    assert written["tasks"] == ["one"]
    assert written["inputs"] == {
        "parcel_desk_tag": parcel_desk.TAG,
        "parcel_desk_commit": parcel_desk.COMMIT,
        "task_manifest": TASK_MANIFEST,
        "task_manifest_path": "tasks/manifest.json",
        "task_manifest_commit": HELD_AT,
        "grader_image": IMAGE.id,
        "architecture": "arm64",
        "latticevine_revisions": None,
        "model_file": None,
    }


@pytest.mark.parametrize(
    ("recorded", "changed", "problem"),
    [
        (parcel_desk.COMMIT, "1" * 40, "but Twinseed pins"),
        (TASK_MANIFEST, OTHER, "the task manifest is"),
        (f'{IMAGE.architecture} = "{IMAGE.id}"', f'arm64 = "{OTHER}"', "on arm64"),
        (f'{IMAGE.architecture} = "{IMAGE.id}", ', "", "recorded nothing"),
    ],
)
def test_a_pinned_input_that_differs_from_its_digest_is_refused(
    tmp_path: Path, recorded: str, changed: str, problem: str
) -> None:
    path = tmp_path / "manifest.toml"
    path.write_text(manifest().replace(recorded, changed))
    log = tmp_path / "ledger.jsonl"

    with pytest.raises(ManifestError, match=problem):
        start(path, ledger_path=log, clone=CLONE, image=IMAGE, tasks=["one"])
    assert not log.exists()


def test_task_files_that_differ_from_the_task_manifest_are_refused_by_name(
    tmp_path: Path,
) -> None:
    copy = tmp_path / "tasks"
    shutil.copytree(tasks.MANIFEST.parent, copy)
    with (copy / "empty-queue" / "request.md").open("a") as request:
        request.write("Also tidy the queue.\n")
    (copy / "rounding-rule" / "checks" / "notes.txt").write_text("stray\n")
    (copy / "timezone-boundary" / "second.patch").unlink()
    path = tmp_path / "manifest.toml"
    path.write_text(manifest())

    with pytest.raises(ManifestError, match="task files differ") as refused:
        start(
            path, ledger_path=tmp_path / "ledger.jsonl", clone=CLONE, image=IMAGE,
            tasks=["empty-queue"], task_root=copy,
        )  # fmt: skip

    assert str(refused.value).endswith(
        ": added rounding-rule/checks/notes.txt;"
        " missing timezone-boundary/second.patch;"
        " changed empty-queue/request.md"
    )


@pytest.mark.parametrize(
    ("entry", "problem"),
    [("version", "a split or version"), ("pin", "the parcel-desk pin")],
)
def test_a_task_manifest_edited_by_hand_is_refused_though_no_file_differs(
    tmp_path: Path, entry: str, problem: str
) -> None:
    copy = tmp_path / "tasks"
    shutil.copytree(tasks.MANIFEST.parent, copy)
    index = json.loads((copy / "manifest.json").read_text())
    if entry == "version":
        index["tasks"]["empty-queue"]["version"] += 1
    else:
        index["parcel_desk"]["tag"] = "v0.0.9"
    edited = (json.dumps(index) + "\n").encode()
    (copy / "manifest.json").write_bytes(edited)
    path = tmp_path / "manifest.toml"
    digest = "sha256:" + hashlib.sha256(edited).hexdigest()
    path.write_text(manifest().replace(TASK_MANIFEST, digest))

    with pytest.raises(ManifestError, match=rf"manifest\.json: {problem}$"):
        start(
            path, ledger_path=tmp_path / "ledger.jsonl", clone=CLONE, image=IMAGE,
            tasks=["empty-queue"], task_root=copy,
        )  # fmt: skip


def test_a_ds_store_in_a_task_folder_does_not_stop_a_study(tmp_path: Path) -> None:
    copy = tmp_path / "tasks"
    shutil.copytree(tasks.MANIFEST.parent, copy)
    for folder in (copy / "empty-queue", copy / "rounding-rule" / "checks"):
        (folder / ".DS_Store").write_bytes(b"Bud1\x00Finder's view settings")
    path = tmp_path / "manifest.toml"
    path.write_text(manifest())

    start(
        path, ledger_path=tmp_path / "ledger.jsonl", clone=CLONE, image=IMAGE,
        tasks=["empty-queue"], task_root=copy,
    )  # fmt: skip

    # `twinseed manifest` would not record it either.
    assert tasks.manifest(copy) == json.loads(tasks.MANIFEST.read_text())


def test_a_live_comparison_checks_latticevine_and_the_model_file(
    tmp_path: Path,
) -> None:
    latticevine = tmp_path / "latticevine"
    git("init", "--quiet", latticevine)
    (latticevine / "README").write_text("a stand-in for the harness\n")
    git("-C", latticevine, "add", "README")
    git("-C", latticevine, "commit", "--quiet", "--message", "harness")
    revision = git("-C", latticevine, "rev-parse", "HEAD").decode().strip()
    weights = tmp_path / "model.gguf"
    weights.write_bytes(b"stand-in weights")
    digest = "sha256:" + hashlib.sha256(b"stand-in weights").hexdigest()
    path = tmp_path / "manifest.toml"
    path.write_text(
        manifest(
            mode="live",
            inputs=f'model_file = "{digest}"',
            config=f'latticevine_revision = "{revision}"\nmodel = "a-local-model"',
        )
    )
    log = tmp_path / "ledger.jsonl"

    def begin() -> None:
        start(
            path, ledger_path=log, clone=CLONE, image=IMAGE,
            latticevine=latticevine, model_file=weights, tasks=["one"],
        )  # fmt: skip

    begin()
    inputs = json.loads(log.read_text())["inputs"]
    assert inputs["latticevine_revisions"] == [revision]
    assert inputs["model_file"] == digest

    weights.write_bytes(b"other weights")
    with pytest.raises(ManifestError, match="the model file"):
        begin()
    path.write_text(path.read_text().replace(revision, "f" * 40))
    with pytest.raises(ManifestError, match="does not hold"):
        begin()
    with pytest.raises(ManifestError, match="needs the Latticevine clone"):
        start(path, ledger_path=log, clone=CLONE, image=IMAGE, tasks=["one"])
    assert len(log.read_text().splitlines()) == 1
