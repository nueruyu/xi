from dataclasses import dataclass, replace

from ._values import EnvironmentId, EnvironmentSpec


@dataclass(frozen=True, slots=True)
class Environment:
    id: EnvironmentId
    spec: EnvironmentSpec

    def reconfigure(self, spec: EnvironmentSpec) -> "Environment":
        return replace(self, spec=spec)
