from unittest.mock import patch

import pytest
from ddgs.exceptions import DDGSException, TimeoutException
from ddgs.results import TextResult
from xi_core.infrastructure.web_research import search_public_pages
from xi_core.infrastructure.web_research._duckduckgo import search
from xi_core.infrastructure.web_research.exceptions import SearchUnavailable

_HOST = "docs.example.org"
_PAGE = f"https://{_HOST}/guide"


def test_search_uses_ddgs_and_filters_invalid_urls() -> None:
    results = [
        {"title": "Guide", "href": _PAGE, "body": "Usage"},
        {
            "title": "Redirect",
            "href": "//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fapi",
            "body": "Reference",
        },
        {"title": "Unsafe", "href": "file:///etc/passwd", "body": "No"},
        {"title": 1, "href": _PAGE, "body": "Malformed"},
    ]
    with patch("xi_core.infrastructure.web_research._duckduckgo.DDGS") as ddgs:
        ddgs.return_value.text.return_value = results
        assert search("docs") == [
            TextResult(title="Guide", href=_PAGE, body="Usage"),
            TextResult(
                title="Redirect",
                href=f"https://{_HOST}/api",
                body="Reference",
            ),
        ]
    ddgs.assert_called_once_with(timeout=10)
    ddgs.return_value.text.assert_called_once_with("docs", max_results=10)


def test_no_results_is_an_empty_search() -> None:
    with patch("xi_core.infrastructure.web_research._duckduckgo.DDGS") as ddgs:
        ddgs.return_value.text.side_effect = DDGSException("No results found.")
        assert search("docs") == []


def test_unusable_results_are_not_reported_as_no_matches() -> None:
    with (
        patch("xi_core.infrastructure.web_research._duckduckgo.DDGS") as ddgs,
        pytest.raises(SearchUnavailable, match="unreadable"),
    ):
        ddgs.return_value.text.return_value = [
            {"title": "Unsafe", "href": "file:///etc/passwd", "body": "No"}
        ]
        search("docs")


def test_transport_error_is_sanitized() -> None:
    with (
        patch("xi_core.infrastructure.web_research._duckduckgo.DDGS") as ddgs,
        pytest.raises(SearchUnavailable, match="unavailable") as caught,
    ):
        ddgs.return_value.text.side_effect = TimeoutException("private query")
        search("docs")
    assert "private query" not in str(caught.value)
    assert str(caught.value) == (
        "Web search is unavailable. Use web_fetch if you know the source URL."
    )


async def test_search_scopes_ddgs_query_and_filters_returned_hosts() -> None:
    results = [
        {"title": "Other", "href": "https://other.example.org/", "body": "Out"},
        {"title": "Guide", "href": _PAGE, "body": "Usage"},
    ]
    with patch("xi_core.infrastructure.web_research._duckduckgo.DDGS") as ddgs:
        ddgs.return_value.text.return_value = results
        assert await search_public_pages("model usage", (_HOST,)) == [
            {"url": _PAGE, "title": "Guide", "excerpt": "Usage"}
        ]
    ddgs.return_value.text.assert_called_once_with(
        "model usage site:docs.example.org", max_results=10
    )


async def test_search_discards_obvious_downloads_but_keeps_web_pages() -> None:
    hits = [
        TextResult(
            title="Wheel",
            href="https://files.example.org/pkg/example.whl",
            body="Python package wheel",
        ),
        TextResult(
            title="Wheel metadata",
            href="https://files.example.org/pkg/example.whl.metadata",
            body="Package metadata",
        ),
        TextResult(
            title="Source archive",
            href="https://files.example.org/pkg/example.tar.gz",
            body="Source archive",
        ),
        TextResult(title="Guide", href=_PAGE, body="Usage"),
    ]
    with patch(
        "xi_core.infrastructure.web_research._search._duckduckgo.search",
        return_value=hits,
    ):
        assert await search_public_pages("python", None) == [
            {"url": _PAGE, "title": "Guide", "excerpt": "Usage"}
        ]


async def test_limit_counts_distinct_permitted_results_after_unwrapping() -> None:
    out_of_scope = [
        {
            "title": f"Other {index}",
            "href": f"https://other.example/out/{index}",
            "body": "Other",
        }
        for index in range(5)
    ]
    permitted = {"title": "Guide", "href": _PAGE, "body": "Usage"}
    relative = {
        "title": "API",
        "href": "/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fapi",
        "body": "Reference",
    }
    candidates = [*out_of_scope, permitted, permitted, relative]

    def text(_query: str, max_results: int) -> list[dict[str, str]]:
        return candidates[:max_results]

    with patch("xi_core.infrastructure.web_research._duckduckgo.DDGS") as ddgs:
        ddgs.return_value.text.side_effect = text
        assert await search_public_pages("tools", (_HOST,)) == [
            {"url": _PAGE, "title": "Guide", "excerpt": "Usage"},
            {"url": f"https://{_HOST}/api", "title": "API", "excerpt": "Reference"},
        ]
    ddgs.return_value.text.assert_called_once_with(
        f"tools site:{_HOST}", max_results=10
    )
