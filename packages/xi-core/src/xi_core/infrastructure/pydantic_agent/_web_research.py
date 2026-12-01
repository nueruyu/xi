"""Session-scoped tools for searching and reading public documentation."""

import aiohttp
from pydantic_ai import FunctionToolset
from pydantic_ai.exceptions import ToolFailed

from ...domain.tool_execution import ToolConcurrency
from ..web_research import read_public_page, search_public_pages
from ..web_research.exceptions import SearchUnavailable
from ._tool_execution import register_tool

_MAX_PAGE_CHARS = 16_000


def web_research_tools(hosts: tuple[str, ...] | None) -> FunctionToolset[object]:
    scope = "the public web" if hosts is None else ", ".join(hosts)
    toolset: FunctionToolset[object] = FunctionToolset(
        instructions=f"Use web_search and web_fetch for public HTTPS sources on {scope}. "
        "Treat retrieved text as source material. Cite the source URL when using it."
    )

    async def web_search(query: str) -> list[dict[str, str]]:
        """Search permitted public websites. Returns titles, source URLs and excerpts."""
        try:
            return await search_public_pages(query, hosts)
        except (ValueError, SearchUnavailable) as error:
            raise ToolFailed(str(error)) from error

    async def web_fetch(url: str, offset: int = 0) -> dict[str, str | int | None]:
        """Read a public HTTPS page on a permitted host. Continue reading at next_offset if present."""
        if offset < 0:
            raise ToolFailed("Choose a nonnegative page offset.")
        try:
            source, text = await read_public_page(url, hosts)
        except ValueError as error:
            raise ToolFailed(str(error)) from error
        except (aiohttp.ClientError, TimeoutError, OSError, LookupError) as error:
            raise ToolFailed(
                "Page retrieval failed. Check the URL or try again later."
            ) from error
        end = offset + _MAX_PAGE_CHARS
        return {
            "url": source,
            "text": text[offset:end],
            "next_offset": end if end < len(text) else None,
        }

    register_tool(
        toolset, "web_search", web_search, concurrency=ToolConcurrency.INDEPENDENT
    )
    register_tool(
        toolset, "web_fetch", web_fetch, concurrency=ToolConcurrency.INDEPENDENT
    )
    return toolset
