import json
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from time import monotonic, sleep
from typing import cast
from unittest.mock import create_autospec

from agent import Agent, AgentObserver, AgentRequest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from xi.application.run import AgentText, CodingAgent, CodingAgentRequest
from xi.composition import AppContainer, Settings
from xi.domain.run import OutputId, RunId
from xi.domain.session import Session, SessionId


class RecordingAgent(CodingAgent):
    def __init__(self) -> None:
        self.runs: list[CodingAgentRequest] = []
        self.record_text: Callable[[RunId, AgentText], Awaitable[None]] | None = None

    async def run(self, request: CodingAgentRequest) -> None:
        self.runs.append(request)
        entries = (
            cast(list[object], json.loads(request.context)["entries"])
            if request.context
            else []
        )
        if self.record_text is not None:
            await self.record_text(
                request.run_id,
                AgentText(
                    f"Completed with {len(entries)} previous runs.",
                    OutputId(f"{request.run_id.value}:test"),
                ),
            )


def make_summary_agent(
    run: Callable[..., Awaitable[dict[str, str]]] | None = None,
) -> Agent:
    agent = create_autospec(Agent, instance=True)

    async def generate(
        request: AgentRequest,
        *,
        output_type: type[BaseModel],
        observer: AgentObserver,
        stream_events: bool,
    ) -> BaseModel:
        if run is None:
            data = {"title": "Recorded work", "content": "Summary of recorded work."}
        else:
            data = await run(
                request,
                output_type=output_type,
                observer=observer,
                stream_events=stream_events,
            )
        return output_type.model_validate(data)

    agent.run.side_effect = generate
    return cast(Agent, agent)


def make_container(
    settings: Settings,
    *,
    agent: CodingAgent,
    summary_agent: Agent | None = None,
    session_summary_agent: Agent | None = None,
    delete_workspace: Callable[[SessionId], Awaitable[None]] | None = None,
    open_workspace: Callable[
        [RunId, Session], AbstractAsyncContextManager[None]
    ] = lambda _run, create_session: nullcontext(),
) -> AppContainer:
    session_agent = session_summary_agent or make_summary_agent()
    container = AppContainer(
        settings,
        agent=agent,
        summary_agent=summary_agent or make_summary_agent(),
        session_summary_agent=session_agent,
        delete_workspace=delete_workspace,
        open_workspace=open_workspace,
    )
    if isinstance(agent, RecordingAgent):
        agent.record_text = container.run_observations.record
    return container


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
