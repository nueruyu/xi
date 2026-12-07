from pathlib import Path

from ._environment_state import EnvironmentState
from .exceptions import EnvironmentOperationError

DEFAULT_FILE_READ_BYTES = 1024 * 1024
_MAX_FILE_READ_MIB = 5


class FileSystem:
    """Read, write and transfer files within a running guest."""

    def __init__(self, state: EnvironmentState) -> None:
        self._state = state

    async def read(
        self, path: str, *, max_bytes: int = DEFAULT_FILE_READ_BYTES
    ) -> bytes:
        self._state.require_usable()
        if not 0 < max_bytes <= _MAX_FILE_READ_MIB * 1024 * 1024:
            raise ValueError(
                f"read limit must be between 1 byte and {_MAX_FILE_READ_MIB} MiB"
            )
        data = bytearray()
        async for chunk in await self._state.sandbox.fs.read_stream(path):
            if len(data) + len(chunk) > max_bytes:
                raise EnvironmentOperationError(
                    "guest file exceeds configured read limit"
                )
            data.extend(chunk)
        return bytes(data)

    async def write(self, path: str, data: bytes) -> None:
        self._state.require_usable()
        await self._state.sandbox.fs.write(path, data)

    async def mkdir(self, path: str) -> None:
        self._state.require_usable()
        await self._state.sandbox.fs.mkdir(path)

    async def copy_from_host(self, source: Path, destination: str) -> None:
        self._state.require_usable()
        await self._state.sandbox.fs.copy_from_host(str(source), destination)

    async def download(self, source: str, destination: Path, *, max_bytes: int) -> None:
        """Transfer one guest artifact with a bound, without mounting the host."""
        self._state.require_usable()
        size = 0
        with destination.open("xb") as output:
            async for chunk in await self._state.sandbox.fs.read_stream(source):
                size += len(chunk)
                if size > max_bytes:
                    raise EnvironmentOperationError(
                        "Guest artifact exceeds the transfer limit."
                    )
                output.write(chunk)
