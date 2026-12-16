"""A task file is checked when it is loaded, and its digests cover every file."""

from pathlib import Path

import pytest

from twinseed.tasks import load

TOML = """\
id = "{id}"
split = "development"
version = 1
required = ["t::a", "t::b"]
intended = {intended}
public = ["tests/test_a.py"]

[plan]
step = "do-it"
command = "python -m pytest tests/test_a.py"
"""


def write(directory: Path, id: str, intended: str = '["t::a"]') -> Path:
    directory.mkdir()
    (directory / "task.toml").write_text(TOML.format(id=id, intended=intended))
    return directory


def test_a_task_loads_and_digests_every_file_it_holds(tmp_path: Path) -> None:
    task = load(write(tmp_path / "example", "example"))
    (task.checks / "__pycache__").mkdir(parents=True)
    (task.checks / "__pycache__" / "x.pyc").write_bytes(b"cache")
    (task.checks / "test_a.py").write_text("")

    assert sorted(task.digests()) == ["checks/test_a.py", "task.toml"]
    assert task.digests()["checks/test_a.py"] == (
        "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


@pytest.mark.parametrize(
    ("id", "intended", "message"),
    [
        ("other", '["t::a"]', "directory named other"),
        ("example", '["t::c"]', "intended cases must be required"),
        ("example", "[]", "at least 1 item"),
    ],
)
def test_a_task_file_that_contradicts_itself_is_refused(
    tmp_path: Path, id: str, intended: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load(write(tmp_path / "example", id, intended))
