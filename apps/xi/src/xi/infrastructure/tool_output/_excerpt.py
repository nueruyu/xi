import json
from bisect import bisect_right

_HEAD_BYTES = 2048
_TAIL_BYTES = 2048
_EXCERPT_BYTES = _HEAD_BYTES + _TAIL_BYTES
_OMITTED = "\n[Output omitted; use xic output-read for saved ranges]\n"


def _encoded_size(text: str) -> int:
    # Bound the escaped JSON representation, including non-ASCII text.
    return len(json.dumps(text))


def _fit(text: str, budget: int, *, tail: bool = False) -> str:
    def excerpt(length: int) -> str:
        if tail:
            return text[-length:] if length else ""
        return text[:length]

    length = bisect_right(
        range(len(text) + 1),
        budget,
        key=lambda n: _encoded_size(excerpt(n)) - 2,
    ) - 1
    return excerpt(length)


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
            text = (self._head + tail).decode("utf-8", errors="replace")
            if _encoded_size(text) <= _EXCERPT_BYTES:
                return text
            middle = len(text) // 2
            head_text, tail_text = text[:middle], text[middle:]
        else:
            head_text = self._head.decode("utf-8", errors="replace")
            tail_text = self._tail.decode("utf-8", errors="replace")
        budget = (_EXCERPT_BYTES - _encoded_size(_OMITTED)) // 2
        return (
            _fit(head_text, budget)
            + _OMITTED
            + _fit(tail_text, budget, tail=True)
        )
