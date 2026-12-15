"""The twinseed command line starts from its installed entry point."""

import subprocess
import sys
from pathlib import Path


def test_help_runs_from_the_entry_point() -> None:
    script = Path(sys.executable).with_name("twinseed")
    result = subprocess.run(
        [script, "--help"], capture_output=True, text=True, timeout=60, check=True
    )
    assert result.stdout.startswith("usage: twinseed")
