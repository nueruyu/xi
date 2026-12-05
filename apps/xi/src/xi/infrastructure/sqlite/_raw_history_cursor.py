import base64
import binascii
import json
from dataclasses import dataclass, replace
from typing import cast

_MAX_CURSOR_LENGTH = 1024
_MAX_SQLITE_INTEGER = (1 << 63) - 1


@dataclass(frozen=True, slots=True)
class HistoryCursor:
    run_order: int
    position: int
    reference: str
    field: int
    offset: int
    through_run: int
    through_event: int

    def at(
        self, run_order: int, position: int, reference: str, field: int, offset: int
    ) -> "HistoryCursor":
        return replace(
            self,
            run_order=run_order,
            position=position,
            reference=reference,
            field=field,
            offset=offset,
        )

    def encode(self) -> str:
        payload = json.dumps(
            [
                self.run_order,
                self.position,
                self.reference,
                self.field,
                self.offset,
                self.through_run,
                self.through_event,
            ],
            separators=(",", ":"),
        ).encode()
        return base64.urlsafe_b64encode(payload).decode().rstrip("=")

    @classmethod
    def decode(cls, token: str) -> "HistoryCursor":
        try:
            if not token or len(token) > _MAX_CURSOR_LENGTH:
                raise ValueError
            value: object = json.loads(
                base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
            )
            if not isinstance(value, list):
                raise ValueError
            parts = cast(list[object], value)
            if len(parts) != 7:
                raise ValueError
            order, position, reference, field, offset, through_run, through_event = (
                parts
            )
            if (
                not isinstance(order, int)
                or not isinstance(position, int)
                or not isinstance(reference, str)
                or not isinstance(field, int)
                or not isinstance(offset, int)
                or not isinstance(through_run, int)
                or not isinstance(through_event, int)
                or not 0 <= order <= through_run <= _MAX_SQLITE_INTEGER
                or not -1 <= position <= _MAX_SQLITE_INTEGER
                or not 0 <= field <= 3
                or not 0 <= offset <= _MAX_SQLITE_INTEGER
                or not 0 <= through_event <= _MAX_SQLITE_INTEGER
            ):
                raise ValueError
            return cls(
                order, position, reference, field, offset, through_run, through_event
            )
        except (ValueError, UnicodeError, binascii.Error) as error:
            raise ValueError("Invalid history cursor.") from error
