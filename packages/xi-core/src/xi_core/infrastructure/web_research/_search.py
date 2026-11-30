import asyncio

from . import _duckduckgo
from ._pages import permitted_url

_RESULT_LIMIT = 5
_QUERY_LIMIT = 400
_TITLE_LIMIT = 300
_EXCERPT_LIMIT = 1200


async def search_public_pages(
    query: str, hosts: tuple[str, ...]
) -> list[dict[str, str]]:
    query = query.strip()
    if not hosts or not 0 < len(query) <= _QUERY_LIMIT:
        raise ValueError(
            f"Search requires a configured host and a query of 1 to {_QUERY_LIMIT} characters."
        )
    sites = " OR ".join(f"site:{host}" for host in hosts)
    scope = f"({sites})" if len(hosts) > 1 else sites
    hits = await asyncio.to_thread(_duckduckgo.search, f"{query} {scope}")
    sources: dict[str, dict[str, str]] = {}
    for item in hits:
        if item.href in sources or not permitted_url(item.href, hosts):
            continue
        sources[item.href] = {
            "url": item.href,
            "title": item.title[:_TITLE_LIMIT],
            "excerpt": item.body[:_EXCERPT_LIMIT],
        }
        if len(sources) == _RESULT_LIMIT:
            break
    return list(sources.values())
