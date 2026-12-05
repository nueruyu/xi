"""Read text pages from a session's permitted HTTPS hosts."""

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin

import aiohttp
from bs4 import BeautifulSoup
from yarl import URL

_MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024
_REDIRECTS = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 5


def permitted_url(value: str, hosts: tuple[str, ...] | None) -> bool:
    if len(value) > 4096 or "\\" in value or any(ord(ch) <= 32 for ch in value):
        return False
    try:
        url = URL(value)
        host = url.raw_host
        return (
            url.scheme == "https"
            and host is not None
            and _public_hostname(host)
            and (hosts is None or host in hosts)
            and url.port == 443
            and url.raw_user is None
            and url.raw_password is None
        )
    except (UnicodeError, ValueError):
        return False


_SocketAddress = tuple[str, int] | tuple[str, int, int, int]


def _public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        ip = ip.ipv4_mapped or ip.sixtofour or ip
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def _public_hostname(host: str) -> bool:
    try:
        return _public_ip(ipaddress.ip_address(host))
    except ValueError:
        hostname = host.rstrip(".")
        return "." in hostname and not hostname.endswith((".localhost", ".local"))


def _public_socket(address: tuple[int, int, int, str, _SocketAddress]) -> socket.socket:
    # Check the actual address selected for connection, after DNS resolution.
    family, kind, protocol, _, sockaddr = address
    if not _public_ip(ipaddress.ip_address(sockaddr[0])):
        raise OSError("Documentation must be on a public network.")
    return socket.socket(family, kind, protocol)


def _page_text(body: bytes, media_type: str, charset: str | None) -> str:
    if media_type in {"text/html", "application/xhtml+xml"}:
        document = BeautifulSoup(body, "html.parser", from_encoding=charset)
        for element in document(["script", "style", "template", "noscript"]):
            element.decompose()
        article = document.find("main") or document.find("article") or document
        for block in article.find_all(
            ["p", "pre", "li", "br", "tr", "h1", "h2", "h3", "h4", "dt", "dd"]
        ):
            block.append("\n")
        return article.get_text().strip()
    if media_type.startswith("text/") or media_type == "application/json":
        return body.decode(charset or "utf-8", errors="replace")
    raise ValueError("Choose an HTML or text document.")


async def read_public_page(url: str, hosts: tuple[str, ...] | None) -> tuple[str, str]:
    async with (
        asyncio.timeout(25),
        aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(socket_factory=_public_socket),
            cookie_jar=aiohttp.DummyCookieJar(),
            headers={
                "Accept": "text/markdown, text/html, text/plain, */*;q=0.1",
            },
        ) as client,
    ):
        for _ in range(_MAX_REDIRECTS + 1):
            if not permitted_url(url, hosts):
                raise ValueError(
                    "Choose an HTTPS URL on one of the session's permitted hosts."
                )
            async with client.get(url, allow_redirects=False) as response:
                if response.status in _REDIRECTS:
                    location = response.headers.get("Location")
                    if not location:
                        raise ValueError("The page redirected without a destination.")
                    url = urljoin(str(response.url), location)
                    continue
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.content.iter_chunked(64 * 1024):
                    if len(body) + len(chunk) > _MAX_DOWNLOAD_BYTES:
                        raise ValueError("The page exceeds the 2 MiB download limit.")
                    body.extend(chunk)
                text = await asyncio.to_thread(
                    _page_text, bytes(body), response.content_type, response.charset
                )
                if not text.strip():
                    raise ValueError("The page contained no readable text.")
                return str(response.url), text
    raise ValueError("The page redirected too many times.")
