import struct
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

MAX_BODY = 64 << 20


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    service: str
    id: int = Field(default=0, ge=0, le=2**64 - 1)
    port: int = Field(default=0, ge=0, le=65535)
    method: str = ""
    path: str = Field(default="", max_length=8192)
    accept: str = Field(default="", max_length=512)
    protocol: str = ""
    encoding: str = ""


@dataclass(frozen=True)
class Reply:
    status: int
    content_type: str
    data: bytes


async def frames(stdout: AsyncIterator[bytes]) -> AsyncGenerator[tuple[Request, bytes]]:
    buffer = bytearray()
    async for chunk in stdout:
        buffer.extend(chunk)
        while len(buffer) >= 8:
            header, size = struct.unpack_from("!II", buffer)
            if not 0 < header <= 16384 or size > MAX_BODY:
                raise ValueError("Invalid guest frame size.")
            end = 8 + header + size
            if len(buffer) < end:
                break
            request = Request.model_validate_json(bytes(buffer[8 : 8 + header]))
            data = bytes(buffer[8 + header : end])
            del buffer[:end]
            yield request, data
    if buffer:
        raise ValueError("Incomplete guest frame.")
