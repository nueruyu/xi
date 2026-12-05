from typing import Literal

LimitKind = Literal["file_bytes", "group_bytes", "total_bytes", "free_bytes", "files"]


class StorageError(RuntimeError):
    pass


class StorageLimitExceeded(StorageError):
    def __init__(self, limit: LimitKind) -> None:
        self.limit = limit
        super().__init__(f"Storage limit exceeded: {limit}.")


class StorageIOError(StorageError):
    pass


class FileAlreadyExists(StorageError):
    pass


class FileNotFound(StorageError):
    pass


class FileBusy(StorageError):
    pass


class InvalidFileKey(StorageError):
    pass
