import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class ContextEntry:
    """Representation keys ordered from most to least detailed."""

    reference: str
    representations: tuple[str, ...]
    priority: int = 0
    required: bool = False

    def __post_init__(self) -> None:
        if not self.reference or not self.representations:
            raise ValueError(
                "A context entry requires a reference and representations."
            )


@dataclass(frozen=True, slots=True)
class SelectedContextEntry:
    reference: str
    content: str
    level: int


@dataclass(frozen=True, slots=True)
class Context:
    entries: tuple[SelectedContextEntry, ...] = ()
    omitted_count: int = 0

    @property
    def text(self) -> str:
        if not self.entries:
            return ""
        return json.dumps(
            {
                "entries": [asdict(entry) for entry in self.entries],
                "omitted_count": self.omitted_count,
            },
            ensure_ascii=False,
        )
