from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Workspace:
    """A working directory inside an environment, not an isolation boundary."""

    path: str


@dataclass(frozen=True, slots=True)
class DiffStat:
    """A bounded file and line summary when the full patch exceeds the review limit."""

    text: str
