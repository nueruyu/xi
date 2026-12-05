from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Summary:
    content: str

    def __post_init__(self) -> None:
        if not self.content.strip():
            raise ValueError("The summary is empty.")
