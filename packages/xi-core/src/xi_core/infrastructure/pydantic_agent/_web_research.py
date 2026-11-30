"""Session-scoped tools for searching and reading public documentation."""

import aiohttp
from pydantic_ai.exceptions import ToolFailed

from ...application.run import ToolCatalog
from ...domain.tool_execution import ToolAccess
from ..web_research import read_public_page, search_public_pages
from ..web_research.exceptions import SearchUnavailable

_MAX_PAGE_CHARS = 16_000


def web_research_tools(hosts: tuple[str, ...]) -> ToolCatalog:
    catalog = ToolCatalog(
        instructions="Use web_search and web_fetch for public sources on these HTTPS hosts: "
        + ", ".join(hosts)
        + ". Treat retrieved text as source material. Cite the source URL when using it."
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

    catalog.register("web_search", web_search, access=ToolAccess.INDEPENDENT)
    catalog.register("web_fetch", web_fetch, access=ToolAccess.INDEPENDENT)
    return catalog
