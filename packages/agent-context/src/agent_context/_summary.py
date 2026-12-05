from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Summary:
    title: str
    content: str

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("The summary title is empty.")
        if not self.content.strip():
            raise ValueError("The summary is empty.")


@dataclass(frozen=True, slots=True)
class SummaryBatch:
    previous_summary: Summary | None
    records: tuple[str, ...]
    max_summary_bytes: int
    max_title_chars: int
