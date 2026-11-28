import json

import httpx
import pytest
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
from xi_core.infrastructure.pydantic_agent import TavilyResearch


async def call_research(research: TavilyResearch, name: str, value: str) -> object:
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
        key = "query" if name == "web_search" else "url"
        return ModelResponse(parts=[ToolCallPart(name, {key: value})])

    await Agent(
        FunctionModel(model), toolsets=[research.for_hosts(("docs.example.org",))]
    ).run("Read the documentation")
    return returned[0]


async def test_research_uses_fixed_provider_and_returns_bounded_sources() -> None:
    page = "https://docs.example.org/usage"

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.tavily.com"
        assert request.headers["authorization"] == "Bearer test"
        payload = json.loads(request.content)
        if request.url.path == "/search":
            assert (
                payload["include_domains"] == ["docs.example.org"]
                and payload["query"] == "model usage"
            )
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "url": "https://sub.docs.example.org/",
                            "title": "Other",
                            "content": "out of scope",
                        },
                        {
                            "url": page,
                            "title": "Usage",
                            "content": "Track model tokens.",
                        },
                    ]
                },
            )
        assert request.url.path == "/extract" and payload["urls"] == [page]
        return httpx.Response(
            200, json={"results": [{"url": page, "raw_content": "x" * 18000}]}
        )

    research = TavilyResearch("test", transport=httpx.MockTransport(respond))
    assert await call_research(research, "web_search", "model usage") == [
        {"url": page, "title": "Usage", "excerpt": "Track model tokens."}
    ]
    assert await call_research(research, "web_fetch", page) == {
        "url": page,
        "text": "x" * 16000,
        "next_offset": 16000,
    }


async def test_fetch_rejects_out_of_scope_url_before_contacting_provider() -> None:
    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("Out-of-scope URL reached the provider")

    research = TavilyResearch("test", transport=httpx.MockTransport(unexpected))
    assert "permitted hosts" in str(
        await call_research(research, "web_fetch", "https://elsewhere.test/doc")
    )


async def test_provider_failure_keeps_response_body_and_key_out_of_tool_output() -> (
    None
):
    research = TavilyResearch(
        "test",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(401, text="sensitive upstream detail")
        ),
    )
    result = await call_research(research, "web_search", "model usage")
    assert "failed" in str(result) and "sensitive" not in str(result)
