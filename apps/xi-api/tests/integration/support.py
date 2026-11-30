from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from time import monotonic, sleep

from fastapi.testclient import TestClient
from xi_api._composition import AppContainer, Settings
from xi_core.application.run import CodingAgent, InferenceRequest, ToolExecutionService
from xi_core.domain.run import RunId
from xi_core.domain.session import Session, SessionId


class RecordingAgent(CodingAgent):
    def __init__(self) -> None:
        self.runs: list[InferenceRequest] = []

    async def infer(
        self, request: InferenceRequest, executions: ToolExecutionService
    ) -> str:
        self.runs.append(request)
        return f"Completed with {len(request.previous_runs)} previous runs."


def make_container(
    settings: Settings,
    *,
    agent: CodingAgent,
    delete_workspace: Callable[[SessionId], Awaitable[None]] | None = None,
    delete_model_history: Callable[[SessionId], Awaitable[None]] | None = None,
    open_workspace: Callable[
        [RunId, Session], AbstractAsyncContextManager[None]
    ] = lambda _run, create_session: nullcontext(),
) -> AppContainer:
    return AppContainer(
        settings,
        agent=agent,
        delete_workspace=delete_workspace,
        delete_model_history=delete_model_history,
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
