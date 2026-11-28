from collections.abc import AsyncGenerator, AsyncIterator, Iterator
from contextlib import asynccontextmanager
from unittest.mock import MagicMock, patch

import aiohttp
import pytest
from ddgs.ddgs import DDGS
from ddgs.exceptions import DDGSException
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from xi_core.infrastructure.pydantic_agent._web_research import web_research_tools
from yarl import URL

_HOST = "docs.example.org"
_PAGE = f"https://{_HOST}/guide"


async def call_research(name: str, **arguments: str | int) -> object:
    returned: list[object] = []

    def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert {tool.name for tool in info.function_tools} == {
            "web_search",
            "web_fetch",
        }
        last = messages[-1]
        assert isinstance(last, ModelRequest)
        for part in last.parts:
            if isinstance(part, ToolReturnPart):
                returned.append(part.content)
                return ModelResponse(parts=[TextPart("Done")])
        return ModelResponse(parts=[ToolCallPart(name, arguments)])

    await Agent(FunctionModel(model), toolsets=[web_research_tools((_HOST,))]).run(
        "Read the documentation"
    )
    return returned[0]


async def test_search_scopes_ddgs_query_and_filters_returned_hosts() -> None:
    with patch.object(
        DDGS,
        "text",
        return_value=[
            {
                "href": "https://other.example.org/",
                "title": "Other",
                "body": "Out of scope",
            },
            {
                "href": "//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fguide",
                "title": "Guide",
                "body": "Usage",
            },
        ],
    ) as search:
        assert await call_research("web_search", query="model usage") == [
            {"url": _PAGE, "title": "Guide", "excerpt": "Usage"}
        ]
    assert "site:docs.example.org" in search.call_args.args[0]
    assert "model usage" in search.call_args.args[0]


async def test_search_engine_failure_is_a_tool_result() -> None:
    with patch.object(DDGS, "text", side_effect=DDGSException("engine details")):
        result = await call_research("web_search", query="model usage")
    assert "unavailable" in str(result) and "engine details" not in str(result)


@pytest.fixture
def pages() -> Iterator[dict[str, tuple[int, str, bytes]]]:
    routes: dict[str, tuple[int, str, bytes]] = {}

    @asynccontextmanager
    async def get(
        url: str, *, allow_redirects: bool
    ) -> AsyncGenerator[aiohttp.ClientResponse]:
        assert not allow_redirects
        status, location, body = routes[url]
        response = MagicMock(spec=aiohttp.ClientResponse)
        response.url = URL(url)
        response.status = status
        response.headers = {"Location": location} if location else {}
        response.content_type = "text/html"
        response.charset = "utf-8"

        async def chunks(size: int) -> AsyncIterator[bytes]:
            for start in range(0, len(body), size):
                yield body[start : start + size]

        response.content.iter_chunked.side_effect = chunks
        yield response

    with patch.object(aiohttp.ClientSession, "get", side_effect=get):
        yield routes


async def test_fetch_returns_final_source_and_paged_text(
    pages: dict[str, tuple[int, str, bytes]],
) -> None:
    pages[_PAGE] = (302, "/reference", b"")
    final = f"https://{_HOST}/reference"
    pages[final] = (
        200,
        "",
        b"<html><script>ignore</script><p>" + b"x" * 18000 + b"</p></html>",
    )
    assert await call_research("web_fetch", url=_PAGE) == {
        "url": final,
        "text": "x" * 16000,
        "next_offset": 16000,
    }
    assert await call_research("web_fetch", url=final, offset=16000) == {
        "url": final,
        "text": "x" * 2000,
        "next_offset": None,
    }


async def test_fetch_stops_at_out_of_scope_redirect_or_download_limit(
    pages: dict[str, tuple[int, str, bytes]],
) -> None:
    pages[_PAGE] = (302, "https://elsewhere.test/", b"")
    assert "permitted hosts" in str(await call_research("web_fetch", url=_PAGE))
    pages[_PAGE] = (200, "", b"x" * (2 * 1024 * 1024 + 1))
    assert "download limit" in str(await call_research("web_fetch", url=_PAGE))
