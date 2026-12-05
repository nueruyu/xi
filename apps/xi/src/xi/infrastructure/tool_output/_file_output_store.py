import asyncio
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from persistent_storage import FileKey, FileWriter, PersistentStorage, StorageLimits
from persistent_storage.exceptions import StorageError, StorageLimitExceeded

from ...application.tool_execution import (
    MAX_OUTPUT_SEARCH_MATCHES,
    CapturedOutput,
    OutputPage,
    OutputStatus,
    OutputStream,
    ToolOutputCapture,
    ToolOutputStore,
)
from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId
from ._excerpt import OutputExcerpt

_MIB = 1024 * 1024
_GIB = 1024 * _MIB
_EXECUTION_BYTES = 64 * _MIB
_LIMITS = StorageLimits(_EXECUTION_BYTES, _GIB, 10 * _GIB, 2 * _GIB, 100_000)
_STREAMS: tuple[OutputStream, ...] = ("stdout", "stderr")


def _key(session: SessionId, execution: ToolExecutionId, stream: OutputStream) -> FileKey:
    return FileKey(session.value, f"{execution.value}-{stream}")


class _Capture(ToolOutputCapture):
    def __init__(self) -> None:
        self.writers: dict[OutputStream, FileWriter] = {}
        self.excerpts = {stream: OutputExcerpt() for stream in _STREAMS}
        self.errors: dict[OutputStream, tuple[OutputStatus, str]] = {}

    def reject(self, stream: OutputStream, error: StorageError) -> None:
        self.errors[stream] = (
            "truncated" if isinstance(error, StorageLimitExceeded) else "failed",
            str(error),
        )

    def _saved(self, stream: OutputStream) -> int:
        writer = self.writers.get(stream)
        return writer.written_bytes if writer is not None else 0

    async def receive(self, stream: OutputStream, data: bytes) -> None:
        self.excerpts[stream].receive(data)
        writer = self.writers.get(stream)
        if writer is None or stream in self.errors:
            return
        remaining = _EXECUTION_BYTES - sum(self._saved(name) for name in _STREAMS)
        try:
            if remaining > 0:
                await writer.write(data[:remaining])
            if len(data) > remaining:
                self.errors[stream] = ("truncated", "Execution output limit exceeded.")
        except StorageError as error:
            self.reject(stream, error)

    def summary(self) -> CapturedOutput:
        stdout, stderr = (self.excerpts[stream] for stream in _STREAMS)
        status: OutputStatus = "complete"
        if any(kind == "failed" for kind, _ in self.errors.values()):
            status = "failed"
        elif self.errors:
            status = "truncated"
        return CapturedOutput(
            stdout.text(),
            stderr.text(),
            stdout.total_bytes,
            stderr.total_bytes,
            self._saved("stdout"),
            self._saved("stderr"),
            status,
            "; ".join(
                f"{name}: {reason}" for name, (_, reason) in self.errors.items()
            )
            or None,
        )


class FileToolOutputStore(ToolOutputStore):
    def __init__(self, root: Path, limits: StorageLimits = _LIMITS) -> None:
        self._root = root
        self._limits = limits
        self._storage: PersistentStorage | None = None
        self._initialization = asyncio.Lock()

    async def _store(self) -> PersistentStorage:
        async with self._initialization:
            if self._storage is None:
                self._storage = await PersistentStorage.open(self._root, self._limits)
            return self._storage

    @asynccontextmanager
    async def capture(
        self, session_id: SessionId, execution_id: ToolExecutionId
    ) -> AsyncIterator[ToolOutputCapture]:
        capture = _Capture()
        async with AsyncExitStack() as stack:
            try:
                store = await self._store()
            except StorageError as error:
                for stream in _STREAMS:
                    capture.reject(stream, error)
            else:
                for stream in _STREAMS:
                    try:
                        capture.writers[stream] = await stack.enter_async_context(
                            store.open_writer(_key(session_id, execution_id, stream))
                        )
                    except StorageError as error:
                        capture.reject(stream, error)
            yield capture

    async def read(
        self,
        session_id: SessionId,
        execution_id: ToolExecutionId,
        stream: OutputStream,
        offset: int,
        limit: int,
        *,
        tail: bool = False,
    ) -> OutputPage:
        try:
            store = await self._store()
            key = _key(session_id, execution_id, stream)
            size = await store.size(key)
            start = max(0, size - limit) if tail else min(offset, size)
            async with store.open_reader(key, offset=start, length=limit) as chunks:
                data = b"".join([chunk async for chunk in chunks])
            return OutputPage(data, start, size)
        except StorageError as error:
            raise ValueError(str(error)) from error

    async def search(
        self,
        session_id: SessionId,
        execution_id: ToolExecutionId,
        stream: OutputStream,
        query: bytes,
        offset: int,
    ) -> list[int]:
        try:
            store = await self._store()
            key = _key(session_id, execution_id, stream)
            matches: list[int] = []
            position, carry = min(offset, await store.size(key)), b""
            overlap = len(query) - 1
            async with store.open_reader(key, offset=position) as chunks:
                async for chunk in chunks:
                    data = carry + chunk
                    start = 0
                    while (index := data.find(query, start)) >= 0:
                        matches.append(position - len(carry) + index)
                        if len(matches) >= MAX_OUTPUT_SEARCH_MATCHES:
                            return matches
                        start = index + 1
                    carry = data[-overlap:] if overlap else b""
                    position += len(chunk)
            return matches
        except StorageError as error:
            raise ValueError(str(error)) from error

    async def delete(self, session_id: SessionId) -> None:
        await (await self._store()).delete_group(session_id.value)
