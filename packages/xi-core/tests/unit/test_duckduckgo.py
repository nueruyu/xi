from unittest.mock import MagicMock, patch

import pytest
from ddgs.exceptions import TimeoutException
from ddgs.http_client import HttpClient
from xi_core.infrastructure.web_research import search_public_pages
from xi_core.infrastructure.web_research._duckduckgo import search
from xi_core.infrastructure.web_research.exceptions import SearchUnavailable

_HOST = "docs.example.org"
_PAGE = f"https://{_HOST}/guide"


@pytest.mark.parametrize(
    ("status", "body", "reason"),
    [
        (202, "<html/>", "HTTP 202"),
        (429, "<html/>", "HTTP 429"),
        (200, '<form id="challenge-form"/>', "HTTP 200"),
        (200, "<html>unexpected layout</html>", "unreadable"),
        (200, "", "unreadable"),
    ],
)
def test_unavailable_engine_does_not_imply_no_matches(
    status: int, body: str, reason: str
) -> None:
    with (
        patch.object(
            HttpClient, "request", return_value=MagicMock(status_code=status, text=body)
        ),
        pytest.raises(SearchUnavailable, match=reason),
    ):
        search("docs")


def test_confirmed_empty_search() -> None:
    page = MagicMock(
        status_code=200, text='<div class="no-results__message">No results</div>'
    )
    with patch.object(HttpClient, "request", return_value=page):
        assert search("docs") == []


def test_transport_error_is_sanitized() -> None:
    with (
        patch.object(
            HttpClient, "request", side_effect=TimeoutException("private query")
        ),
        pytest.raises(SearchUnavailable, match="unavailable") as caught,
    ):
        search("docs")
    assert "private query" not in str(caught.value)


@pytest.mark.parametrize(
    "html",
    [
        "<style>.no-results__message { display: none }</style><main>Unexpected page</main>",
        '<div class="page-body">New layout</div>',
    ],
)
def test_layout_text_without_an_actual_result_is_not_an_empty_search(html: str) -> None:
    with (
        patch.object(
            HttpClient, "request", return_value=MagicMock(status_code=200, text=html)
        ),
        pytest.raises(SearchUnavailable, match="unreadable"),
    ):
        search("docs")


async def test_search_scopes_ddgs_query_and_filters_returned_hosts() -> None:
    page = MagicMock(
        status_code=200,
        text=(
            '<div class="result__body"><h2>Other</h2><a href="https://other.example.org/">Out of scope</a></div>'
            '<div class="result__body"><h2>Guide</h2><a href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fguide">Usage</a></div>'
        ),
    )
    with patch.object(HttpClient, "request", return_value=page) as search:
        assert await search_public_pages("model usage", (_HOST,)) == [
            {"url": _PAGE, "title": "Guide", "excerpt": "Usage"}
        ]
    assert search.call_args.kwargs["data"]["q"] == "model usage site:docs.example.org"


async def test_limit_counts_distinct_permitted_results_after_unwrapping() -> None:
    out_of_scope = '<div class="result__body"><h2>Other</h2><a href="https://other.example/out">Other</a></div>'
    permitted = (
        '<div class="result__body"><h2>Guide</h2><a href="'
        + _PAGE
        + '">Usage</a></div>'
    )
    relative = '<div class="result__body"><h2>API</h2><a href="/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fapi">Reference</a></div>'
    page = MagicMock(status_code=200, text=out_of_scope * 5 + permitted * 2 + relative)
    with patch.object(HttpClient, "request", return_value=page):
        assert await search_public_pages("tools", (_HOST,)) == [
            {"url": _PAGE, "title": "Guide", "excerpt": "Usage"},
            {"url": f"https://{_HOST}/api", "title": "API", "excerpt": "Reference"},
        ]
