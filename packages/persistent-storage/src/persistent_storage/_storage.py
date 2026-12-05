import asyncio
import os
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Self, TypeVar

from ._models import FileKey, StorageLimits
from ._paths import create_file, private_directory, require_private, validate_id
from ._quota import Quota
from ._writer import FileWriter
from .exceptions import FileAlreadyExists, FileBusy, FileNotFound, StorageIOError

_CHUNK_BYTES = 64 * 1024
T = TypeVar("T")


async def _io(operation: Callable[[], T]) -> T:
    task = asyncio.create_task(asyncio.to_thread(operation))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # A worker thread cannot be cancelled. Complete its accounting first.
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not task.cancelled():
            task.exception()
        raise
    except OSError as error:
        raise StorageIOError("Storage I/O failed.") from error


class PersistentStorage:
    """One owner process and one instance per private POSIX storage root."""

    def __init__(self, root: Path, limits: StorageLimits) -> None:
        self._root = root
        self._quota = Quota(root, limits)
        self._lock = Lock()
        self._writers: dict[FileKey, object] = {}
        self._readers: dict[FileKey, int] = {}
        private_directory(root, parents=True)
        for group in root.iterdir():
            validate_id(group.name)
            require_private(group, directory=True)
            for path in group.iterdir():
                key = FileKey(group.name, validate_id(path.name))
                info = require_private(path, directory=False)
                self._quota.set_size(key, info.st_size)

    @classmethod
    async def open(cls, root: Path, limits: StorageLimits) -> Self:
        return await _io(lambda: cls(root.absolute(), limits))

    def _path(self, key: FileKey) -> Path:
        return self._root / validate_id(key.group_id) / validate_id(key.file_id)

    def _existing(self, key: FileKey) -> Path:
        path = self._path(key)
        if key not in self._quota.sizes:
            raise FileNotFound("Stored file not found.")
        require_private(path.parent, directory=True)
        require_private(path, directory=False)
        return path

    def open_writer(self, key: FileKey) -> AbstractAsyncContextManager[FileWriter]:
        return self._open_writer(key)

    @asynccontextmanager
    async def _open_writer(self, key: FileKey) -> AsyncGenerator[FileWriter]:
        owner = object()
        written = 0

        def begin() -> None:
            with self._lock:
                path = self._path(key)
                if key in self._quota.sizes:
                    raise FileAlreadyExists("Stored file already exists.")
                self._quota.check_create()
                private_directory(path.parent)
                try:
                    create_file(path)
                except OSError:
                    if not any(path.parent.iterdir()):
                        path.parent.rmdir()
                    raise
                self._quota.set_size(key, 0)
                self._writers[key] = owner

        def finish() -> None:
            with self._lock:
                if self._writers.get(key) is owner:
                    del self._writers[key]

        async def append(data: bytes) -> None:
            def write() -> None:
                nonlocal written
                with self._lock:
                    if self._writers.get(key) is not owner:
                        raise FileBusy("Writer is closed.")
                    path = self._existing(key)
                    self._quota.check_write(key, len(data))
                    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
                    try:
                        remaining = memoryview(data)
                        while remaining:
                            count = os.write(fd, remaining)
                            if count <= 0:
                                raise StorageIOError("Storage write made no progress.")
                            written += count
                            self._quota.set_size(key, written)
                            remaining = remaining[count:]
                    finally:
                        os.close(fd)

            if data:
                await _io(write)

        try:
            await _io(begin)
            yield FileWriter(append, lambda: written)
        finally:
            await _io(finish)

    def open_reader(
        self, key: FileKey, *, offset: int = 0, length: int | None = None
    ) -> AbstractAsyncContextManager[AsyncIterator[bytes]]:
        return self._open_reader(key, offset, length)

    @asynccontextmanager
    async def _open_reader(
        self, key: FileKey, offset: int, length: int | None
    ) -> AsyncGenerator[AsyncIterator[bytes]]:
        if offset < 0 or (length is not None and length < 0):
            raise ValueError("Read range must be nonnegative.")
        fd: int | None = None

        def begin() -> None:
            nonlocal fd
            with self._lock:
                path = self._existing(key)
                if key in self._writers:
                    raise FileBusy("Stored file is being written.")
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                self._readers[key] = self._readers.get(key, 0) + 1

        def finish() -> None:
            nonlocal fd
            with self._lock:
                if fd is not None:
                    os.close(fd)
                    fd = None
                    self._readers[key] -= 1
                    if not self._readers[key]:
                        del self._readers[key]

        async def chunks() -> AsyncIterator[bytes]:
            position, remaining = offset, length
            while remaining is None or remaining > 0:
                count = (
                    _CHUNK_BYTES if remaining is None else min(_CHUNK_BYTES, remaining)
                )

                def read() -> bytes:
                    with self._lock:
                        if fd is None:
                            raise FileBusy("Reader is closed.")
                        return os.pread(fd, count, position)

                data = await _io(read)
                if not data:
                    return
                position += len(data)
                if remaining is not None:
                    remaining -= len(data)
                yield data

        try:
            await _io(begin)
            yield chunks()
        finally:
            await _io(finish)

    async def size(self, key: FileKey) -> int:
        def size() -> int:
            with self._lock:
                self._existing(key)
                return self._quota.sizes[key]

        return await _io(size)

    async def usage(self, group_id: str | None = None) -> int:
        def usage() -> int:
            with self._lock:
                if group_id is not None:
                    validate_id(group_id)
                return self._quota.usage(group_id)

        return await _io(usage)

    def _require_idle(self, key: FileKey) -> None:
        if key in self._writers or key in self._readers:
            raise FileBusy("Stored file is in use.")

    def _delete(self, key: FileKey) -> None:
        path = self._existing(key)
        path.unlink()
        self._quota.remove(key)
        if not any(path.parent.iterdir()):
            path.parent.rmdir()

    async def delete(self, key: FileKey) -> None:
        def delete() -> None:
            with self._lock:
                self._path(key)
                self._require_idle(key)
                if key in self._quota.sizes:
                    self._delete(key)

        await _io(delete)

    async def delete_group(self, group_id: str) -> None:
        def delete() -> None:
            with self._lock:
                validate_id(group_id)
                keys = [key for key in self._quota.sizes if key.group_id == group_id]
                for key in keys:
                    self._require_idle(key)
                for key in keys:
                    self._delete(key)
                group = self._root / group_id
                if group.exists():
                    require_private(group, directory=True)
                    group.rmdir()

        await _io(delete)
