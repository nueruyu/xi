"""DDGS metasearch adapter."""

import logging
from urllib.parse import parse_qs, urlsplit

from ddgs import DDGS  # pyright: ignore[reportUnknownVariableType]
from ddgs.exceptions import DDGSException
from ddgs.results import TextResult

from .exceptions import SearchUnavailable

_log = logging.getLogger(__name__)
_FETCH_HINT = "Use web_fetch if you know the source URL."
_SEARCH_UNAVAILABLE = f"Web search is unavailable. {_FETCH_HINT}"
_UNREADABLE_MESSAGE = f"Web search returned unreadable search results. {_FETCH_HINT}"
_NO_RESULTS_MESSAGE = "No results found."
_DDGS_TIMEOUT_SECONDS = 10
_DDGS_CANDIDATE_LIMIT = 10
_DDG_HOSTS = {"duckduckgo.com", "html.duckduckgo.com"}


def _target(link: str) -> str | None:
    try:
        url = urlsplit(link)
        if url.path == "/l/" and (url.hostname in _DDG_HOSTS or link.startswith("/l/")):
            link = parse_qs(url.query).get("uddg", [""])[0]
            url = urlsplit(link)
        if url.scheme in {"http", "https"} and url.hostname:
            return link
    except ValueError:
        pass
    return None


def search(query: str) -> list[TextResult]:
    try:
        results = DDGS(timeout=_DDGS_TIMEOUT_SECONDS).text(
            query, max_results=_DDGS_CANDIDATE_LIMIT
        )
    except DDGSException as exc:
        if str(exc) == _NO_RESULTS_MESSAGE:
            return []
        _log.warning("Web search unavailable (%s)", type(exc).__name__)
        raise SearchUnavailable(_SEARCH_UNAVAILABLE) from exc
    except Exception as exc:
        _log.warning("Web search failed (%s)", type(exc).__name__)
        raise SearchUnavailable(_SEARCH_UNAVAILABLE) from exc

    hits: list[TextResult] = []
    for result in results:
        title = result.get("title")
        href = result.get("href")
        body = result.get("body")
        if (
            not isinstance(title, str)
            or not isinstance(href, str)
            or not isinstance(body, str)
        ):
            continue
        if url := _target(href):
            hits.append(TextResult(title=title, href=url, body=body))
    if results and not hits:
        _log.warning("Web search returned no usable results")
        raise SearchUnavailable(_UNREADABLE_MESSAGE)
    return hits
