from collections.abc import Mapping
from dataclasses import dataclass

MAX_BODY = 64 << 20


@dataclass(frozen=True)
class Request:
    service: str
    method: str
    path: str
    headers: Mapping[str, str]


@dataclass(frozen=True)
class Reply:
    status: int
    content_type: str
    data: bytes
    reason: str | None = None
