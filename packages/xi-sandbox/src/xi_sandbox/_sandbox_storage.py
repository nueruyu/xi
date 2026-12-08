import asyncio
import shutil
from contextlib import suppress
from pathlib import Path

from ._boot_record import BootRecord
from ._persistent_disk import PersistentDisk


class SandboxStorage:
    """Persistent boot metadata and writable disk of one named sandbox."""

    def __init__(self, directory: Path, original_name: str) -> None:
        self.directory = directory
        self.original_name = original_name
        self.disk = PersistentDisk(directory)

    def load(self, initial_https_hosts: tuple[str, ...] = ()) -> BootRecord:
        return BootRecord.load(self.directory, self.original_name, initial_https_hosts)

    def save(self, record: BootRecord) -> None:
        record.save(self.directory)

    async def delete(self) -> None:
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self.directory)
