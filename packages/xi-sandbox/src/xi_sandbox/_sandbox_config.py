from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from microsandbox import Network

from ._defaults import DEFAULT_VM_CPUS, DEFAULT_VM_MEMORY_MIB
from ._network import guest_network


@dataclass(frozen=True, slots=True)
class SandboxConfig:
    """Trusted startup settings; never expose these as model tool arguments."""

    image: str
    cpus: int = DEFAULT_VM_CPUS
    memory_mib: int = DEFAULT_VM_MEMORY_MIB
    https_hosts: tuple[str, ...] = ()
    bridge_socket: Path | None = None
    environment: Mapping[str, str] | None = None
    network: Network | None = None

    def __post_init__(self) -> None:
        if not self.image or self.cpus < 1 or self.memory_mib < 1:
            raise ValueError("Sandbox image, CPU count and memory must be valid.")
        if self.network is not None and self.https_hosts:
            raise ValueError("Choose either an HTTPS allowlist or a native network.")

    def guest_network(self) -> Network:
        if self.network is not None:
            return self.network
        return guest_network(tuple(dict.fromkeys(self.https_hosts)))
