from dataclasses import dataclass

from ._defaults import DEFAULT_VM_CPUS, DEFAULT_VM_MEMORY_MIB


@dataclass(frozen=True, slots=True)
class SandboxConfig:
    """VM resources, independent of the guest execution interface."""

    image: str
    cpus: int = DEFAULT_VM_CPUS
    memory_mib: int = DEFAULT_VM_MEMORY_MIB
