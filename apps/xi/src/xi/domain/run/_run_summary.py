from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RunSummary:
    title: str
    content: str

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("The summary title is empty.")
        if not self.content.strip():
            raise ValueError("A run summary must not be empty.")
