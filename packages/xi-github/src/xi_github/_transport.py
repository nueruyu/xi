import base64
import json
from http import HTTPStatus

import httpx

from ._app import Access, InstallationToken
from ._proxy_protocol import MAX_TRANSFER, ProxyReply
from ._source import GITHUB_API_URL, GITHUB_URL


class GitHubTransport:
    def __init__(self, client: httpx.AsyncClient, token: InstallationToken) -> None:
        self._client = client
        self._token = token

    async def send_api(
        self,
        repositories: tuple[str, ...],
        access: Access,
        method: str,
        path: str,
        *,
        body: dict[str, object] | None = None,
        accept: str | None = None,
    ) -> ProxyReply:
        token = await self._token(repositories, access)
        headers = {"Authorization": "Bearer " + token}
        if accept is not None:
            headers["Accept"] = accept
        if method != "GET":
            headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode() if body is not None else b""
        return await self._send(method, GITHUB_API_URL + path, headers, data)

    async def send_git(
        self,
        repository: str,
        access: Access,
        method: str,
        path: str,
        headers: dict[str, str],
        data: bytes,
    ) -> ProxyReply:
        token = await self._token((repository,), access)
        auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        return await self._send(
            method,
            GITHUB_URL + path,
            {**headers, "Authorization": "Basic " + auth},
            data,
        )

    async def _send(
        self, method: str, url: str, headers: dict[str, str], data: bytes
    ) -> ProxyReply:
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
