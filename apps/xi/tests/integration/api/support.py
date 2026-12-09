import json
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from time import monotonic, sleep
from typing import cast

from agent_context import Summary
from fastapi.testclient import TestClient
from xi.application.run import CodingAgent, CodingAgentRequest
from xi.composition import AppContainer, Settings
from xi.domain.run import RunId
from xi.domain.session import Session, SessionId
from xi.infrastructure.agent_context import ObserveUsage, SummaryInference


class RecordingAgent(CodingAgent):
    def __init__(self) -> None:
        self.runs: list[CodingAgentRequest] = []

    async def run(self, request: CodingAgentRequest) -> str:
        self.runs.append(request)
        entries = (
            cast(list[object], json.loads(request.context)["entries"])
            if request.context
            else []
        )
        return f"Completed with {len(entries)} previous runs."


class StubSummaryInference(SummaryInference):
    def __init__(
        self,
        generate: Callable[[str, str, ObserveUsage], Awaitable[Summary]],
    ) -> None:
        self._generate = generate

    async def generate(
        self, content: str, instructions: str, observe: ObserveUsage
    ) -> Summary:
        return await self._generate(content, instructions, observe)


class RecordingSummaryInference(SummaryInference):
    async def generate(
        self, content: str, instructions: str, observe: ObserveUsage
    ) -> Summary:
        return Summary("Recorded work", "Summary of recorded work.")


def make_container(
    settings: Settings,
    *,
    agent: CodingAgent,
    summary_inference: SummaryInference | None = None,
    session_summary_inference: SummaryInference | None = None,
    delete_workspace: Callable[[SessionId], Awaitable[None]] | None = None,
    open_workspace: Callable[
        [RunId, Session], AbstractAsyncContextManager[None]
    ] = lambda _run, create_session: nullcontext(),
) -> AppContainer:
    return AppContainer(
        settings,
        agent=agent,
        summary_inference=summary_inference or RecordingSummaryInference(),
        session_summary_inference=session_summary_inference
        or RecordingSummaryInference(),
        delete_workspace=delete_workspace,
        open_workspace=open_workspace,
    )


class DeletionLog:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    async def delete(self, session_id: SessionId) -> None:
        self.deleted.append(session_id.value)


def create_environment(client: TestClient) -> str:
    response = client.post(
        "/api/environments",
        json={
            "name": "Development",
            "image": "python:3.11",
            "repositories": ["https://github.com/Example/One.git", "example/two"],
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["environment"]["id"])


def create_session(client: TestClient, environment: str) -> str:
    response = client.post(
        "/api/sessions", json={"environment_id": environment, "title": "First"}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["session"]["id"])


def wait_completed(client: TestClient, session: str) -> None:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(f"/api/sessions/{session}")
        assert response.status_code == 200
        if response.json()["runs"][-1]["status"] == "completed":
            return
        sleep(0.05)
    raise AssertionError("The worker did not complete the run.")
