from contextlib import nullcontext
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from xi.application.run import CodingAgentRequest
from xi.composition import AppContainer, Settings
from xi.domain.run import RunId
from xi.presentation.api.main import create_app

from .support import (
    RecordingAgent,
    create_environment,
    create_session,
    make_summary_agent,
)


def test_publication_approvals_survive_reconnect_not_restart_and_stop_cancels_pending(
    tmp_path: Path,
) -> None:
    from xi.application.publication import (
        PublicationAuthorizationService,
        PublicationDiff,
        PublicationDiffReader,
    )
    from xi.domain.publication import (
        BranchTarget,
        PublicationProposal,
        PullRequestProposal,
    )

    class PublishingAgent(RecordingAgent):
        authorization: PublicationAuthorizationService

        async def run(self, request: CodingAgentRequest) -> None:
            if request.instruction == "inspect":
                return
            proposal = PullRequestProposal(
                BranchTarget("example/one", f"xi/session-{request.session_id.value}"),
                "a" * 40,
                "main",
                "Review changes",
                "Notes",
            )
            allowed = await self.authorization.authorize(
                request.session_id, request.run_id, proposal
            )
            if allowed and request.instruction == "fail after approval":
                raise RuntimeError("Model did not finish.")

    def publishing_container(path: Path) -> AppContainer:
        agent = PublishingAgent()

        class TestPublicationDiffReader(PublicationDiffReader):
            async def read(
                self, run_id: RunId, proposal: PublicationProposal
            ) -> PublicationDiff:
                assert run_id.value
                assert proposal.target.repository == "example/one"
                assert proposal.commit == "a" * 40
                return PublicationDiff("b" * 40, "+Review this committed change.")

        container = AppContainer(
            Settings(path),
            agent=agent,
            summary_agent=make_summary_agent(),
            session_summary_agent=make_summary_agent(),
            open_workspace=lambda _run, create_session: nullcontext(),
            publication_diff_reader=TestPublicationDiffReader(),
        )
        agent.authorization = container.publication_authorization
        return container

    def wait_for(client: TestClient, path: str, status: str) -> None:
        deadline = monotonic() + 5
        while monotonic() < deadline:
            if client.get(path).json()["runs"][-1]["status"] == status:
                return
            sleep(0.025)
        pytest.fail(f"The run did not become {status}.")

    def pending_id(client: TestClient, path: str) -> str:
        deadline = monotonic() + 5
        while monotonic() < deadline:
            pending = client.get(path).json()["pending"]
            if pending:
                assert pending[0]["commit"] == "a" * 40
                assert pending[0]["title"] == "Review changes"
                return str(pending[0]["id"])
            sleep(0.025)
        pytest.fail("The agent did not request publication.")

    container = publishing_container(tmp_path)
    with TestClient(create_app(container), base_url="http://localhost") as client:
        environment = create_environment(client)
        session = create_session(client, environment)
        other = create_session(client, environment)
        path = f"/api/sessions/{session}"
        approval_path = f"{path}/publication-approvals"
        other_path = f"/api/sessions/{other}"

        assert (
            client.post(
                f"{path}/messages", json={"prompt": "fail after approval"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        session_cards = {
            item["id"]: item for item in client.get("/api/sessions").json()["sessions"]
        }
        assert session_cards[session]["work_state"] == "approval"
        assert session_cards[other]["work_state"] is None
        run_views = client.get(f"{path}/run-page").json()
        assert run_views["runs"][0]["status"] == "running"
        diff_path = f"{approval_path}/{approval_id}/diff"
        assert client.get(diff_path).json() == {
            "base_commit": "b" * 40,
            "commit": "a" * 40,
            "patch": "+Review this committed change.",
        }
        assert (
            client.get(
                f"{other_path}/publication-approvals/{approval_id}/diff"
            ).status_code
            == 404
        )
        assert pending_id(client, approval_path) == approval_id
        # The inbox exposes pending approvals before the history write commits.
        deadline = monotonic() + 5
        while monotonic() < deadline:
            if any(
                item["kind"] == "approval_requested"
                for item in client.get(path).json()["events"]
            ):
                break
            sleep(0.025)
        else:
            pytest.fail("The approval request was not recorded in session history.")
        assert not any(
            item["kind"] == "pull_request" for item in client.get(path).json()["events"]
        )
        assert (
            client.post(
                f"{other_path}/messages", json={"prompt": "inspect"}
            ).status_code
            == 202
        )
        wait_for(client, other_path, "completed")
        assert (
            client.post(
                f"{other_path}/publication-approvals/{approval_id}",
                json={"decision": "once"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "session"}
            ).status_code
            == 204
        )
        wait_for(client, path, "failed")
        assert client.get(diff_path).status_code == 404
        grants = client.get(approval_path).json()["grants"]
        assert grants == [
            {
                "action": "pull_request",
                "repository": "example/one",
                "branch": f"xi/session-{session}",
                "number": None,
                "comment_id": None,
            }
        ]
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "once"}
            ).status_code
            == 404
        )

        assert (
            client.post(
                f"{path}/messages", json={"prompt": "publish again"}
            ).status_code
            == 202
        )
        wait_for(client, path, "completed")
        assert client.get(approval_path).json()["pending"] == []
        assert client.post(f"{approval_path}/revoke", json=grants[0]).status_code == 204
        assert client.get(approval_path).json()["grants"] == []

        run_id = client.post(
            f"{path}/messages", json={"prompt": "stop before approval"}
        ).json()["run"]["id"]
        approval_id = pending_id(client, approval_path)
        assert client.post(f"{path}/runs/{run_id}/stop").status_code == 202
        wait_for(client, path, "stopped")
        assert client.get(approval_path).json()["pending"] == []
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "once"}
            ).status_code
            == 404
        )

        assert (
            client.post(
                f"{path}/messages", json={"prompt": "publish for this session"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "session"}
            ).status_code
            == 204
        )
        wait_for(client, path, "completed")
        assert client.get(approval_path).json()["grants"] == grants

        assert (
            client.post(
                f"{path}/managed-targets",
                json={"repository": "example/one", "number": 17, "managed": True},
            ).status_code
            == 204
        )
        assert not any(
            target["number"] == 17
            for target in client.get(f"{other_path}/publication-approvals").json()[
                "managed_targets"
            ]
        )

    restarted = publishing_container(tmp_path)
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        state = client.get(approval_path).json()
        assert state["pending"] == []
        assert state["grants"] == []
        assert {"repository": "example/one", "branch": None, "number": 17} in state[
            "managed_targets"
        ]
        assert (
            client.post(
                f"{path}/managed-targets",
                json={"repository": "example/one", "number": 17, "managed": False},
            ).status_code
            == 204
        )
        assert not any(
            target["number"] == 17
            for target in client.get(approval_path).json()["managed_targets"]
        )
        assert (
            client.post(
                f"{path}/messages", json={"prompt": "deny publication"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "deny"}
            ).status_code
            == 204
        )
        wait_for(client, path, "completed")
        assert not any(
            event["kind"] == "pull_request"
            for event in client.get(path).json()["events"]
        )
