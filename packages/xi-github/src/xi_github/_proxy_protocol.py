from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

MAX_TRANSFER = 64 << 20


class ProxyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    service: str
    method: str
    path: str = Field(max_length=8192)
    accept: str = Field(default="", max_length=512)
    protocol: str = ""
    encoding: str = ""


@dataclass(frozen=True)
class ProxyReply:
    status: int
    content_type: str
    data: bytes
