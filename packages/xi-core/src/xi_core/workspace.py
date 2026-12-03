from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DiffStat:
    """A bounded file and line summary when the full patch exceeds the review limit."""

    text: str
