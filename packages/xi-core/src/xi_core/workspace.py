from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Workspace:
    """A working directory inside an environment, not an isolation boundary."""

    path: str
