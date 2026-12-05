from collections.abc import Awaitable, Callable


class FileWriter:
    def __init__(
        self,
        append: Callable[[bytes], Awaitable[None]],
        size: Callable[[], int],
    ) -> None:
        self._append = append
        self._size = size

    @property
    def written_bytes(self) -> int:
        return self._size()

    async def write(self, data: bytes) -> None:
        await self._append(data)
