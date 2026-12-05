from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RunSummary:
    content: str

    def __post_init__(self) -> None:
        if not self.content.strip():
            raise ValueError("A run summary must not be empty.")
