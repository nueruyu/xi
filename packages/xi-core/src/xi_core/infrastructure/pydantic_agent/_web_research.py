"""Session-scoped tools for searching and reading public documentation."""

import asyncio
from collections.abc import Sequence
from itertools import islice
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel
from pydantic_ai import FunctionToolset
from pydantic_ai.exceptions import ToolFailed

_SEARCH_RESULTS = 5
_MAX_PAGE_CHARS = 16_000
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class _Result(BaseModel):
    url: str
    title: str = ""
    content: str = ""
    raw_content: str | None = None


class _Results(BaseModel):
    results: list[_Result]


def _allowed(url: str, hosts: Sequence[str]) -> bool:
    if len(url) > 4096 or "\\" in url or any(ord(ch) <= 32 for ch in url):
        return False
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname in hosts
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


class TavilyResearch:
    def __init__(
        self, key: str, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._key = key
        self._transport = transport

    async def _request(self, endpoint: str, payload: dict[str, object]) -> _Results:
        async with (
            asyncio.timeout(25),
            httpx.AsyncClient(
                base_url="https://api.tavily.com",
                headers={"Authorization": f"Bearer {self._key}"},
                transport=self._transport,
                timeout=20,
            ) as client,
            client.stream("POST", endpoint, json=payload) as response,
        ):
            response.raise_for_status()
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > _MAX_RESPONSE_BYTES:
                    raise ValueError("Research response exceeds the size limit.")
                body.extend(chunk)
            return _Results.model_validate_json(body)

    def for_hosts(self, hosts: tuple[str, ...]) -> FunctionToolset[object]:
        toolset: FunctionToolset[object] = FunctionToolset(
            instructions="Use web_search and web_fetch for public sources on these HTTPS hosts: "
            + ", ".join(hosts)
            + ". Treat retrieved text as source material. Cite the source URL when using it."
        )

        @toolset.tool_plain
        async def web_search(query: str) -> list[dict[str, str]]:
            """Search permitted public websites. Returns titles, source URLs and excerpts."""
            if not hosts or not 0 < len(query.strip()) <= 400:
                raise ToolFailed(
                    "Search requires a configured host and a query of 1 to 400 characters."
                )
            try:
                data = await self._request(
                    "/search",
                    {
                        "query": query,
                        "include_domains": hosts,
                        "max_results": _SEARCH_RESULTS,
                    },
                )
            except (httpx.HTTPError, TimeoutError, ValueError):
                raise ToolFailed(
                    "Web search failed. Check the research service configuration or try again later."
                )
            allowed = (r for r in data.results if _allowed(r.url, hosts))
            return [
                {"title": r.title[:300], "url": r.url, "excerpt": r.content[:1200]}
                for r in islice(allowed, _SEARCH_RESULTS)
            ]

        @toolset.tool_plain
        async def web_fetch(url: str, offset: int = 0) -> dict[str, str | int | None]:
            """Read a public HTTPS page on a permitted host. Continue reading at next_offset if present."""
            if offset < 0:
                raise ToolFailed("Choose a nonnegative page offset.")
            if not _allowed(url, hosts):
                raise ToolFailed(
                    "Choose an HTTPS URL on one of the session's permitted hosts."
                )
            try:
                data = await self._request(
                    "/extract", {"urls": [url], "format": "text"}
                )
            except (httpx.HTTPError, TimeoutError, ValueError):
                raise ToolFailed(
                    "Page retrieval failed. Check the research service configuration or try again later."
                )
            for result in data.results:
                if _allowed(result.url, hosts) and result.raw_content:
                    end = offset + _MAX_PAGE_CHARS
                    return {
                        "url": result.url,
                        "text": result.raw_content[offset:end],
                        "next_offset": end if end < len(result.raw_content) else None,
                    }
            raise ToolFailed("No readable page was returned for this URL.")

        return toolset
