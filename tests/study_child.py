"""Run the scripted study and kill this process during one slot's attempt.

python study_child.py <study directory> <grader image ID> <architecture> <slot ID>
"""

import os
import signal
import sys
from pathlib import Path
from typing import Any

from twinseed import parcel_desk, scripted, study
from twinseed.grader import GraderImage
from twinseed.runner import Slot

MANIFEST = Path("studies/scripted/manifest.toml")


def main(study_directory: Path, image: GraderImage, killed: str) -> None:
    canned = scripted.driver

    def driver(directory: Path) -> scripted.Driver:
        drive = canned(directory)

        def die(slot: Slot, run_id: str) -> tuple[dict[str, Any], bytes | None]:
            if slot.id == killed:
                os.kill(os.getpid(), signal.SIGKILL)
            return drive(slot, run_id)

        return die

    scripted.driver = driver
    study.run(MANIFEST, study_directory, clone=parcel_desk.clone_path(), image=image)


if __name__ == "__main__":
    main(Path(sys.argv[1]), GraderImage(sys.argv[2], sys.argv[3]), sys.argv[4])
