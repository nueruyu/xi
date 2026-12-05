from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FileKey:
    group_id: str
    file_id: str


@dataclass(frozen=True, slots=True)
class StorageLimits:
    max_file_bytes: int
    max_group_bytes: int
    max_total_bytes: int
    min_free_bytes: int
    max_total_files: int

    def __post_init__(self) -> None:
        if (
            min(
                self.max_file_bytes,
                self.max_group_bytes,
                self.max_total_bytes,
                self.max_total_files,
            )
            <= 0
            or self.min_free_bytes < 0
        ):
            raise ValueError(
                "Storage limits must be positive (free space may be zero)."
            )
