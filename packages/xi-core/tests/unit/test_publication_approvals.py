import asyncio
from typing import Literal

from xi_core.application.publication import PublicationAuthorizationService
from xi_core.domain.publication import (
    PublicationTarget,
    PullRequestProposal,
    PushProposal,
)
from xi_core.domain.run import RunId
from xi_core.domain.session import SessionId
from xi_core.infrastructure.runtime import InMemoryPublicationConfirmationInbox


async def test_publication_approval_is_bound_to_proposal_or_session_scope() -> None:
    approvals = PublicationAuthorizationService(InMemoryPublicationConfirmationInbox())
    session = SessionId("one")
    other_session = SessionId("other")
    run = RunId("run")
    target = PublicationTarget("example/one", "xi/session-one")
    proposal = PullRequestProposal(target, "a" * 40, "main", "Review", "")
    scope = proposal.scope

    async def decide(decision: Literal["once", "session"]) -> bool:
        waiting = asyncio.create_task(approvals.authorize(session, run, proposal))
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
    assert await approvals.authorize(
        session,
        RunId("next"),
        PullRequestProposal(target, "b" * 40, "main", "Later PR", ""),
    )

    for owner, proposed in [
        (other_session, proposal),
        (session, PushProposal(target, "c" * 40)),
        (
            session,
            PullRequestProposal(
                PublicationTarget("example/two", target.branch),
                "c" * 40,
                "main",
                "Review",
                "",
            ),
        ),
        (
            session,
            PullRequestProposal(
                PublicationTarget(target.repository, "different"),
                "c" * 40,
                "main",
                "Review",
                "",
            ),
        ),
    ]:
        waiting = asyncio.create_task(approvals.authorize(owner, run, proposed))
        await asyncio.sleep(0)
        pending = approvals.state(owner).pending
        assert len(pending) == 1 and not waiting.done()
        assert approvals.decide(owner, pending[0].id, "deny")
        assert not await waiting

    approvals.revoke(session, scope)
    assert approvals.state(session).grants == ()
    assert await decide("session")
    assert (
        PublicationAuthorizationService(InMemoryPublicationConfirmationInbox())
        .state(session)
        .grants
        == ()
    )
    approvals.forget_session_grants(session)
    assert approvals.state(session).grants == ()
