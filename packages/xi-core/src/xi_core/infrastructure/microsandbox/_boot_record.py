import json
from pathlib import Path
from typing import NamedTuple

_BOOT_RECORD = "boot.json"
_LEGACY_SANDBOX_ID = "sandbox-id"


class BootRecord(NamedTuple):
    """The id is absent until the SDK confirms creation of the recorded name."""

    name: str
    sandbox_id: str | None
    https_hosts: tuple[str, ...]

    @classmethod
    def load(
        cls, directory: Path, original_name: str, original_hosts: tuple[str, ...]
    ) -> "BootRecord":
        record = directory / _BOOT_RECORD
        if record.exists():
            name, sandbox_id, hosts = json.loads(record.read_text())
            return cls(name, sandbox_id, tuple(hosts))
        legacy = directory / _LEGACY_SANDBOX_ID
        return cls(
            original_name,
            legacy.read_text() if legacy.exists() else None,
            original_hosts,
        )

    def save(self, directory: Path) -> None:
        record = directory / _BOOT_RECORD
        pending = record.with_suffix(".pending")
        pending.write_text(json.dumps(self))
        pending.replace(record)
