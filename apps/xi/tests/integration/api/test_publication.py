from contextlib import nullcontext
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from xi.application.run import CodingAgentRequest, CodingAgentResult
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
    from contextlib import closing
    from sqlite3 import connect

    from xi.application.publication import (
        PublicationCandidate,
        PublicationDiff,
        PublicationGateway,
        PublishChanges,
        PullRequestLink,
    )
    from xi.domain.publication import (
        PublicationProposal,
        PublicationTarget,
        PullRequestProposal,
    )

    class PublicationAdapter(PublicationGateway):
        def __init__(self, container: AppContainer) -> None:
            self._container = container

        async def candidate(
            self, run_id: RunId, repository: str
        ) -> PublicationCandidate:
            run = await self._container.run_repository.get(run_id)
            assert run is not None
            return PublicationCandidate(
                PublicationTarget(repository, f"xi/session-{run.session_id.value}"),
                "a" * 40,
                "main",
                already_pushed=True,
            )

        async def push(self, run_id: RunId, proposal: PublicationProposal) -> str:
            return proposal.commit

        async def open_pull_request(
            self, run_id: RunId, proposal: PullRequestProposal
        ) -> PullRequestLink:
            return PullRequestLink(
                "https://github.com/example/one/pull/1", proposal.title
            )

    class PublishingAgent(RecordingAgent):
        publish: PublishChanges

        async def run(self, request: CodingAgentRequest) -> CodingAgentResult:
            if request.instruction == "inspect":
                return CodingAgentResult("Inspected.")
            result = await self.publish.open_pull_request(
                request.run_id, "example/one", "Review changes", "Notes"
            )
            if result is not None and request.instruction == "fail after publication":
                raise RuntimeError("Model did not finish.")
            return CodingAgentResult("Finished.")

    def publishing_container(path: Path) -> AppContainer:
        agent = PublishingAgent()

        async def read_diff(
            run_id: RunId, proposal: PublicationProposal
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
            read_publication_diff=read_diff,
        )
        agent.publish = PublishChanges(
            container.run_repository,
            PublicationAdapter(container),
            container.publication_authorization,
            container.record_publication,
            container.transaction_scope,
            container.session_repository,
            container.history_recorder,
        )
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
                f"{path}/messages", json={"prompt": "fail after publication"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        session_cards = {
            item["id"]: item for item in client.get("/api/sessions").json()["sessions"]
        }
        assert session_cards[session]["work_state"] == "approval"
        assert session_cards[other]["work_state"] is None
        run_views = client.get(f"{path}/runs").json()
        assert "partial" not in run_views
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

    restarted = publishing_container(tmp_path)
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        assert client.get(approval_path).json() == {"pending": [], "grants": []}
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
        assert (
            sum(
                event["kind"] == "pull_request"
                for event in client.get(path).json()["events"]
            )
            == 3
        )

    with closing(connect(tmp_path / "xi.sqlite3")) as database:
        assert database.execute(
            "SELECT r.status, p.commit_sha, p.pull_request_url FROM run_publications p "
            "JOIN runs r ON p.run_id = r.id WHERE p.action = 'pull_request' ORDER BY p.id"
        ).fetchall() == [
            (status, "a" * 40, "https://github.com/example/one/pull/1")
            for status in ("failed", "completed", "completed")
        ]
