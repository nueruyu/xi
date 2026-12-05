import os
from uuid import uuid4

import pytest
from sefios import SessionScope, Tools, domain

pytestmark = pytest.mark.e2e
infer = domain("xi.tests.live_smoke").infer

_SENTINEL = "xi-smoke-Q7C4-81K2"


class LookupTool:
    def __init__(self) -> None:
        self.keys_read: list[str] = []

    async def lookup(self, key: str) -> str:
        """Read a value by key from the test-only lookup store."""
        self.keys_read.append(key)
        return _SENTINEL if key == "verification-token" else "not found"


class SmokeAgent:
    _lookup: Tools[LookupTool]

    def __init__(self, lookup: LookupTool) -> None:
        self._lookup = lookup

    @infer
    async def read_verification_token(self) -> str:
        """Use the lookup tool to read the key 'verification-token'.

        Return the exact retrieved value without any additional text.
        """
        ...


async def test_live_tool_call_round_trip() -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        pytest.fail("OPENAI_API_KEY is required for live LLM E2E tests")

    model = os.environ.get("XI_E2E_MODEL", "gpt-4o-mini")
    tool = LookupTool()
    scope = SessionScope(model=model, max_steps=8)

    async with scope.session(session_id=f"xi-e2e-{uuid4()}"):
        result = await SmokeAgent(tool).read_verification_token()

    assert "verification-token" in tool.keys_read
    assert result == _SENTINEL
