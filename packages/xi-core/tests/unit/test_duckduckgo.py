from unittest.mock import MagicMock, patch

import pytest
from ddgs.exceptions import DDGSException, TimeoutException
from ddgs.http_client import HttpClient
from xi_core.infrastructure.pydantic_agent._duckduckgo import search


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
        pytest.raises(DDGSException, match=reason),
    ):
        search("docs", 5)


def test_confirmed_empty_search() -> None:
    page = MagicMock(
        status_code=200, text='<div class="no-results__message">No results</div>'
    )
    with patch.object(HttpClient, "request", return_value=page):
        assert search("docs", 5) == []


def test_transport_error_is_sanitized() -> None:
    with (
        patch.object(
            HttpClient, "request", side_effect=TimeoutException("private query")
        ),
        pytest.raises(DDGSException, match="unavailable") as caught,
    ):
        search("docs", 5)
    assert "private query" not in str(caught.value)
