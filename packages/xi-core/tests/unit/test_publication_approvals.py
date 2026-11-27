import asyncio
from typing import Literal

from xi_core.domain.run import PublicationProposal, PublicationScope, RunId
from xi_core.domain.session import SessionId
from xi_core.infrastructure.runtime import InMemoryPublicationApprovals


async def test_publication_approval_is_bound_to_proposal_or_session_scope() -> None:
    approvals = InMemoryPublicationApprovals()
    session = SessionId("one")
    other_session = SessionId("other")
    run = RunId("run")
    scope = PublicationScope("pull_request", "example/one", "xi/session-one")
    proposal = PublicationProposal(scope, "a" * 40)

    async def decide(decision: Literal["once", "session"]) -> bool:
        waiting = asyncio.create_task(approvals.request(session, run, proposal))
        await asyncio.sleep(0)
        pending = approvals.state(session).pending
        assert (
            len(pending) == 1 and pending[0].proposal == proposal and not waiting.done()
        )
        request_id = pending[0].id
        assert not approvals.decide(other_session, request_id, "once")
        assert approvals.decide(session, request_id, decision)
        assert not approvals.decide(session, request_id, "session")
        return await waiting

    assert await decide("once")
    assert approvals.state(session).grants == ()
    assert await decide("session")
    assert approvals.state(session).grants == (scope,)
    assert await approvals.request(
        session, RunId("next"), PublicationProposal(scope, "b" * 40)
    )

    for owner, target in [
        (other_session, scope),
        (session, PublicationScope("push", scope.repository, scope.branch)),
        (session, PublicationScope(scope.action, "example/two", scope.branch)),
        (session, PublicationScope(scope.action, scope.repository, "different")),
    ]:
        waiting = asyncio.create_task(
            approvals.request(owner, run, PublicationProposal(target, "c" * 40))
        )
        await asyncio.sleep(0)
        pending = approvals.state(owner).pending
        assert len(pending) == 1 and not waiting.done()
        assert approvals.decide(owner, pending[0].id, "deny")
        assert not await waiting

    approvals.revoke(session, scope)
    assert approvals.state(session).grants == ()
    assert await decide("session")
    assert InMemoryPublicationApprovals().state(session).grants == ()
    approvals.clear_session(session)
    assert approvals.state(session).grants == ()
