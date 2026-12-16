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
        Draft202012Validator(self._schema(message)).validate(document)
        return document

    def trim(self, document: Any, message: str) -> Any:
        """`document` with only the properties `message`'s schema defines, at
        every level: what else a sender added, such as a model's reasoning, is
        dropped. Nothing is checked; read() does that."""
        schema = self._schema(message)

        def keep(value: Any, part: dict[str, Any]) -> Any:
            while "$ref" in part:  # only references within the same schema
                target: Any = schema
                for step in part["$ref"].removeprefix("#/").split("/"):
                    target = target[step]
                part = target
            if isinstance(value, dict) and "properties" in part:
                fields = part["properties"]
                return {k: keep(v, fields[k]) for k, v in value.items() if k in fields}
            if isinstance(value, list) and "items" in part:
                return [keep(item, part["items"]) for item in value]
            return value

        return keep(document, schema)

    def _schema(self, message: str) -> dict[str, Any]:
        schema_file = self._messages / message / "schema.json"
        loaded: dict[str, Any] = json.loads(schema_file.read_text(encoding="utf-8"))
        return loaded
