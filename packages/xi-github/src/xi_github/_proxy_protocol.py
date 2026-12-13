from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

MAX_TRANSFER = 64 * 1024 * 1024
GITHUB_API_SERVICE = "api"
GIT_SERVICE = "git"
GRAPHQL_PATH = "/graphql"

_MAX_PROXY_PATH_CHARS = 8192
_MAX_ACCEPT_HEADER_CHARS = 512


class ProxyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    service: str
    method: str
    path: str = Field(max_length=_MAX_PROXY_PATH_CHARS)
    accept: str = Field(default="", max_length=_MAX_ACCEPT_HEADER_CHARS)
    protocol: str = ""
    encoding: str = ""


@dataclass(frozen=True)
class ProxyReply:
    status: int
    content_type: str
    data: bytes
