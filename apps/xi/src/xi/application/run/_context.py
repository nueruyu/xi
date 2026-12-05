from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SelectedContextEntry:
    reference: str
    content: str
    level: int


@dataclass(frozen=True, slots=True)
class Context:
    entries: tuple[SelectedContextEntry, ...] = ()
    omitted_count: int = 0
