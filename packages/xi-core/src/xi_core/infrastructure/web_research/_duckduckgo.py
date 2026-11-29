"""Read the search response before DDGS discards non-200 statuses."""

import logging
import os
from dataclasses import replace
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from ddgs.engines.duckduckgo import Duckduckgo
from ddgs.results import TextResult

from .exceptions import SearchUnavailable

_log = logging.getLogger(__name__)
_FETCH_HINT = "Use web_fetch if you know the source URL."
_DDG_HOSTS = {"duckduckgo.com", "html.duckduckgo.com"}


def _page_marker(html: str) -> Literal["challenge", "empty"] | None:
    # Ordinary result pages need only the DDGS parser.
    if not any(
        marker in html
        for marker in ("challenge-form", "anomaly-modal", "no-results__message")
    ):
        return None
    document = BeautifulSoup(html, "html.parser")
    if document.select_one("form#challenge-form, [class*='anomaly-modal']"):
        return "challenge"
    if document.select_one(".no-results__message"):
        return "empty"
    return None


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
        engine = Duckduckgo(proxy=os.environ.get("DDGS_PROXY"), timeout=10)
        payload = engine.build_payload(query, "us-en", "moderate", None)
        response = engine.http_client.request(
            engine.search_method, engine.search_url, data=payload
        )
        status = int(response.status_code)
        html = response.text if status == 200 else ""
    except Exception as exc:
        _log.warning("DuckDuckGo transport failed (%s)", type(exc).__name__)
        raise SearchUnavailable(f"DuckDuckGo is unavailable. {_FETCH_HINT}") from exc

    marker = _page_marker(html)
    if status != 200 or marker == "challenge":
        _log.warning("DuckDuckGo search unavailable (HTTP %d)", status)
        raise SearchUnavailable(
            f"DuckDuckGo did not serve search results (HTTP {status}). {_FETCH_HINT}"
        )

    unreadable = f"DuckDuckGo returned an unreadable search page. {_FETCH_HINT}"
    try:
        candidates = engine.post_extract_results(engine.extract_results(html))
        hits = [
            replace(item, href=url)
            for item in candidates
            if (url := _target(item.href))
        ]
    except Exception as exc:
        _log.warning("DuckDuckGo HTML parsing failed (%s)", type(exc).__name__)
        raise SearchUnavailable(unreadable) from exc
    if hits or marker == "empty":
        return hits
    _log.warning("DuckDuckGo returned an unrecognized search page (HTTP %d)", status)
    raise SearchUnavailable(unreadable)
