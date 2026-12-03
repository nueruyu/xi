import asyncio
from urllib.parse import urlsplit

from . import _duckduckgo
from ._pages import permitted_url

_RESULT_LIMIT = 5
_QUERY_LIMIT = 400
_TITLE_LIMIT = 300
_EXCERPT_LIMIT = 1200
_DOWNLOAD_SUFFIXES = (
    ".apk",
    ".bz2",
    ".deb",
    ".dmg",
    ".exe",
    ".gz",
    ".iso",
    ".jar",
    ".msi",
    ".pkg",
    ".rar",
    ".rpm",
    ".tar",
    ".tar.gz",
    ".tgz",
    ".whl",
    ".whl.metadata",
    ".xz",
    ".zip",
    ".7z",
)


def _is_download_url(value: str) -> bool:
    try:
        return urlsplit(value).path.casefold().endswith(_DOWNLOAD_SUFFIXES)
    except ValueError:
        return True


async def search_public_pages(
    query: str, hosts: tuple[str, ...] | None
) -> list[dict[str, str]]:
    query = query.strip()
    if not 0 < len(query) <= _QUERY_LIMIT:
        raise ValueError(f"Search requires a query of 1 to {_QUERY_LIMIT} characters.")
    if hosts == ():
        raise ValueError("No hosts are permitted for web research.")
    if hosts:
        sites = " OR ".join(f"site:{host}" for host in hosts)
        scope = f"({sites})" if len(hosts) > 1 else sites
        query = f"{query} {scope}"
    hits = await asyncio.to_thread(_duckduckgo.search, query)
    sources: dict[str, dict[str, str]] = {}
    for item in hits:
        if (
            item.href in sources
            or not permitted_url(item.href, hosts)
            or _is_download_url(item.href)
        ):
            continue
        sources[item.href] = {
            "url": item.href,
            "title": item.title[:_TITLE_LIMIT],
            "excerpt": item.body[:_EXCERPT_LIMIT],
        }
        if len(sources) == _RESULT_LIMIT:
            break
    return list(sources.values())
