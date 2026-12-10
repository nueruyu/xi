import pytest
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.exceptions import ConflictError
from xi.domain.run import RunId
from xi.domain.session import Session, SessionId


def _session() -> Session:
    return Session(
        SessionId("session"),
        EnvironmentId("environment"),
        EnvironmentSpec("Test", "python", (RepositorySource("example/project"),)),
        "Test session",
        "2026-01-01T00:00:00Z",
    )


def test_workspace_can_only_be_released_by_its_run() -> None:
    session = _session()
    first, next_run = RunId("first"), RunId("next")
    reserved = session.reserve_workspace(first)

    assert reserved.active_run_id == first
    assert session.active_run_id is None
    with pytest.raises(ConflictError, match="already uses"):
        reserved.reserve_workspace(next_run)
    with pytest.raises(ConflictError, match="does not hold"):
        reserved.release_workspace(next_run)
    with pytest.raises(ConflictError, match="before deleting"):
        reserved.begin_deletion(has_queued_runs=False)

    assert (
        reserved.release_workspace(first).reserve_workspace(next_run).active_run_id
        == next_run
    )


def test_deleting_session_refuses_new_work_and_allows_cleanup_retry() -> None:
    session = _session()
    with pytest.raises(ConflictError, match="before deleting"):
        session.begin_deletion(has_queued_runs=True)

    deleting = session.begin_deletion(has_queued_runs=False)
    assert deleting.deleting
    assert deleting.begin_deletion(has_queued_runs=False) == deleting
    with pytest.raises(ConflictError, match="is deleting"):
        deleting.require_open()
    with pytest.raises(ConflictError, match="is deleting"):
        deleting.reserve_workspace(RunId("new"))


def test_session_owns_its_update_timestamp() -> None:
    session = _session()
    assert session.updated_at == session.created_at
    assert session.rename(session.title or "") == session
    assert session.with_policy(session.policy) == session
    renamed = session.rename("Renamed")
    assert renamed.updated_at > session.updated_at
    assert session.title == "Test session"
    assert session.record_activity().updated_at > session.updated_at
