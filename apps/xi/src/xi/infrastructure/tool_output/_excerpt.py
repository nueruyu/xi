_HEAD_BYTES = 2048
_TAIL_BYTES = 2048
_OMITTED = "\n[Output omitted; read the saved output by execution ID]\n"


class OutputExcerpt:
    def __init__(self) -> None:
        self.total_bytes = 0
        self._head = bytearray()
        self._tail = bytearray()

    def receive(self, data: bytes) -> None:
        self.total_bytes += len(data)
        self._head.extend(data[: _HEAD_BYTES - len(self._head)])
        self._tail.extend(data[-_TAIL_BYTES:])
        del self._tail[:-_TAIL_BYTES]

    def text(self) -> str:
        if self.total_bytes <= len(self._head) + len(self._tail):
            rest = self.total_bytes - len(self._head)
            tail = self._tail[-rest:] if rest else b""
            return (self._head + tail).decode("utf-8", errors="replace")
        return (
            self._head.decode("utf-8", errors="replace")
            + _OMITTED
            + self._tail.decode("utf-8", errors="replace")
        )
