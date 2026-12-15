"""Shared messages, read against the schemas of the pinned parcel-desk copy.

No field is defined here: every rule comes from the pinned schema.
"""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from twinseed import parcel_desk


class Reader:
    def __init__(self, clone: Path) -> None:
        parcel_desk.verify(clone)
        self._messages = clone / "contract" / "messages"

    def read(self, document: Any, message: str) -> Any:
        """Return `document` if it is a valid `message`, such as "attempt_record/v1".

        Raises jsonschema.ValidationError otherwise. Unknown properties are
        accepted, as the schemas allow; an unknown value in a listed field is not.
        """
        schema_file = self._messages / message / "schema.json"
        schema = json.loads(schema_file.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(document)
        return document
