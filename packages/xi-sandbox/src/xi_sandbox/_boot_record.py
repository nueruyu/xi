import json
from pathlib import Path
from typing import NamedTuple

from ._defaults import DEFAULT_VM_CPUS, DEFAULT_VM_MEMORY_MIB
from ._sandbox_config import SandboxConfig

_BOOT_RECORD = "boot.json"
_LEGACY_SANDBOX_ID = "sandbox-id"


class BootRecord(NamedTuple):
    """Last requested startup configuration and the confirmed physical VM ID."""

    name: str
    sandbox_id: str | None
    https_hosts: tuple[str, ...]
    bridge_socket: str | None = None
    image: str | None = None
    cpus: int = DEFAULT_VM_CPUS
    memory_mib: int = DEFAULT_VM_MEMORY_MIB
    environment_digest: str | None = None

    @classmethod
    def load(
        cls, directory: Path, original_name: str, original_hosts: tuple[str, ...]
    ) -> "BootRecord":
        record = directory / _BOOT_RECORD
        if record.exists():
            name, sandbox_id, hosts, *settings = json.loads(record.read_text())
            return cls(name, sandbox_id, tuple(hosts), *settings)
        legacy = directory / _LEGACY_SANDBOX_ID
        return cls(
            original_name,
            legacy.read_text() if legacy.exists() else None,
            original_hosts,
        )

    @classmethod
    def for_config(
        cls, name: str, config: SandboxConfig, environment_digest: str
    ) -> "BootRecord":
        return cls(
            name,
            None,
            tuple(sorted(set(config.https_hosts))),
            str(config.bridge_socket) if config.bridge_socket is not None else None,
            config.image,
            config.cpus,
            config.memory_mib,
            environment_digest,
        )

    def matches(self, desired: "BootRecord") -> bool:
        # Legacy records did not persist the image or the environment digest.
        return (
            set(self.https_hosts) == set(desired.https_hosts)
            and self.bridge_socket == desired.bridge_socket
            and self.image in (None, desired.image)
            and self.cpus == desired.cpus
            and self.memory_mib == desired.memory_mib
            and self.environment_digest in (None, desired.environment_digest)
        )

    def save(self, directory: Path) -> None:
        record = directory / _BOOT_RECORD
        pending = record.with_suffix(".pending")
        pending.write_text(json.dumps(self))
        pending.replace(record)
