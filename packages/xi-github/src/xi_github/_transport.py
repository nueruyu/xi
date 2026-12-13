import base64
from http import HTTPStatus

import httpx

from ._app import Access, InstallationToken
from ._proxy_protocol import MAX_TRANSFER, ProxyReply

API_URL = "https://api.github.com"


class GitHubTransport:
    def __init__(self, client: httpx.AsyncClient, token: InstallationToken) -> None:
        self._client = client
        self._token = token

    async def send(
        self,
        repositories: tuple[str, ...],
        access: Access,
        method: str,
        url: str,
        headers: dict[str, str],
        data: bytes = b"",
    ) -> ProxyReply:
        token = await self._token(repositories, access)
        if url.startswith(API_URL + "/"):
            headers["Authorization"] = "Bearer " + token
        else:
            auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            headers["Authorization"] = "Basic " + auth
        async with self._client.stream(
            method, url, headers=headers, content=data, follow_redirects=False
        ) as response:
            if (
                HTTPStatus.MULTIPLE_CHOICES
                <= response.status_code
                < HTTPStatus.BAD_REQUEST
            ):
                raise ValueError("GitHub redirects are not forwarded.")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > MAX_TRANSFER:
                    raise ValueError("GitHub response exceeds the transfer limit.")
                body.extend(chunk)
            return ProxyReply(
                response.status_code,
                response.headers.get("Content-Type", "application/octet-stream"),
                bytes(body),
            )
