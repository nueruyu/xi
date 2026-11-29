"""Read the search response before DDGS discards non-200 statuses."""

import logging
import os

from ddgs.engines.duckduckgo import Duckduckgo
from ddgs.exceptions import DDGSException
from ddgs.results import TextResult

_log = logging.getLogger(__name__)


def search(query: str, limit: int) -> list[TextResult]:
    try:
        engine = Duckduckgo(proxy=os.environ.get("DDGS_PROXY"), timeout=10)
        payload = engine.build_payload(query, "us-en", "moderate", None)
        response = engine.http_client.request(
            engine.search_method, engine.search_url, data=payload
        )
    except DDGSException as exc:
        _log.warning("DuckDuckGo transport failed (%s)", type(exc).__name__)
        raise DDGSException(
            "DuckDuckGo is unavailable. Use web_fetch if you know the source URL."
        ) from exc
    status = int(response.status_code)
    if (
        status != 200
        or 'id="challenge-form"' in response.text
        or 'class="anomaly-modal' in response.text
    ):
        _log.warning("DuckDuckGo search unavailable (HTTP %d)", status)
        raise DDGSException(
            f"DuckDuckGo did not serve search results (HTTP {status}). "
            "Use web_fetch if you know the source URL."
        )
    unreadable = "DuckDuckGo returned an unreadable search page. Use web_fetch if you know the source URL."
    try:
        hits = engine.post_extract_results(engine.extract_results(response.text))
    except Exception as exc:
        _log.warning("DuckDuckGo HTML parsing failed (%s)", type(exc).__name__)
        raise DDGSException(unreadable) from exc
    if hits or "no-results__message" in response.text:
        return hits[:limit]
    _log.warning("DuckDuckGo returned an unrecognized search page (HTTP %d)", status)
    raise DDGSException(unreadable)
