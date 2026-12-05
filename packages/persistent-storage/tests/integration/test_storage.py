import asyncio
from pathlib import Path

import pytest
from persistent_storage import FileKey, PersistentStorage, StorageLimits
from persistent_storage.exceptions import (
    FileAlreadyExists,
    FileBusy,
    InvalidFileKey,
    StorageIOError,
    StorageLimitExceeded,
)

_LIMITS = StorageLimits(8, 12, 16, 0, 4)


async def test_persistence_ranges_and_deletion(tmp_path: Path) -> None:
    root = tmp_path / "data"
    store = await PersistentStorage.open(root, _LIMITS)
    key = FileKey("session", "output")
    async with store.open_writer(key) as writer:
        await writer.write(b"abc")
        await writer.write(b"def")
        assert writer.written_bytes == 6
        with pytest.raises(FileBusy):
            async with store.open_reader(key):
                pass
    assert (root.stat().st_mode & 0o777) == 0o700
    assert ((root / "session" / "output").stat().st_mode & 0o777) == 0o600
    reopened = await PersistentStorage.open(root, _LIMITS)
    async with reopened.open_reader(key, offset=2, length=3) as chunks:
        assert b"".join([part async for part in chunks]) == b"cde"
        with pytest.raises(FileBusy):
            await reopened.delete_group("session")
    assert await reopened.usage() == 6
    with pytest.raises(FileAlreadyExists):
        async with reopened.open_writer(key):
            pass
    await reopened.delete_group("session")
    assert await reopened.usage() == 0


async def test_parallel_writes_cannot_exceed_group_quota(tmp_path: Path) -> None:
    store = await PersistentStorage.open(tmp_path / "data", _LIMITS)

    async def write(name: str) -> int:
        async with store.open_writer(FileKey("group", name)) as writer:
            try:
                await writer.write(b"12345678")
            except StorageLimitExceeded as error:
                assert error.limit == "group_bytes"
            return writer.written_bytes

    assert sorted(await asyncio.gather(write("one"), write("two"))) == [0, 8]
    assert await store.usage("group") == 8


async def test_partial_output_retained_on_exception(tmp_path: Path) -> None:
    store = await PersistentStorage.open(tmp_path / "data", _LIMITS)
    key = FileKey("group", "output")
    with pytest.raises(StorageLimitExceeded):
        async with store.open_writer(key) as writer:
            await writer.write(b"1234")
            await writer.write(b"56789")
    assert await store.size(key) == 4


async def test_rejects_unsafe_paths(tmp_path: Path) -> None:
    root = tmp_path / "data"
    store = await PersistentStorage.open(root, _LIMITS)
    with pytest.raises(InvalidFileKey):
        async with store.open_writer(FileKey("..", "escape")):
            pass
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(StorageIOError):
        await PersistentStorage.open(root, _LIMITS)
