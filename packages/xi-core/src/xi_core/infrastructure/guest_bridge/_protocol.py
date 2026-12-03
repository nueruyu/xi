from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

MAX_BODY = 64 << 20


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    service: str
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
