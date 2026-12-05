import os
from pathlib import Path

from ._models import FileKey, StorageLimits
from .exceptions import LimitKind, StorageLimitExceeded


class Quota:
    def __init__(self, root: Path, limits: StorageLimits) -> None:
        self._root = root
        self._limits = limits
        self.sizes: dict[FileKey, int] = {}
        self._groups: dict[str, int] = {}
        self._total = 0

    def usage(self, group_id: str | None) -> int:
        return self._total if group_id is None else self._groups.get(group_id, 0)

    def set_size(self, key: FileKey, size: int) -> None:
        delta = size - self.sizes.get(key, 0)
        self.sizes[key] = size
        self._groups[key.group_id] = self.usage(key.group_id) + delta
        self._total += delta

    def remove(self, key: FileKey) -> None:
        self.set_size(key, 0)
        del self.sizes[key]
        if self._groups[key.group_id] == 0:
            del self._groups[key.group_id]

    def check_create(self) -> None:
        if len(self.sizes) >= self._limits.max_total_files:
            raise StorageLimitExceeded("files")
        self._check_free(1)

    def check_write(self, key: FileKey, length: int) -> None:
        checks: tuple[tuple[LimitKind, int, int], ...] = (
            ("file_bytes", self.sizes[key], self._limits.max_file_bytes),
            ("group_bytes", self.usage(key.group_id), self._limits.max_group_bytes),
            ("total_bytes", self._total, self._limits.max_total_bytes),
        )
        for kind, size, limit in checks:
            if size + length > limit:
                raise StorageLimitExceeded(kind)
        self._check_free(length)

    def _check_free(self, length: int) -> None:
        info = os.statvfs(self._root)
        block = info.f_frsize
        allocation = ((length + block - 1) // block) * block
        if info.f_bavail * block - allocation < self._limits.min_free_bytes:
            raise StorageLimitExceeded("free_bytes")
