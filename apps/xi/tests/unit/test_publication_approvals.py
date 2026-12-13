import asyncio
from contextlib import nullcontext
from typing import Literal
from unittest.mock import create_autospec

import pytest
from xi.application import TransactionScope
from xi.application.publication import (
    ManagedTargetService,
    PublicationAuthorizationService,
)
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.publication import (
    BranchTarget,
    PullRequestProposal,
    PushProposal,
)
from xi.domain.run import RunId
from xi.domain.session import Session, SessionId, SessionRepository
from xi.infrastructure.runtime import InMemoryPublicationConfirmationInbox


async def test_publication_approval_is_bound_to_proposal_or_session_scope() -> None:
    approvals = PublicationAuthorizationService(InMemoryPublicationConfirmationInbox())
    session = SessionId("one")
    other_session = SessionId("other")
    run = RunId("run")
    target = BranchTarget("example/one", "xi/session-one")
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
                BranchTarget("example/two", target.branch),
                "c" * 40,
                "main",
                "Review",
                "",
            ),
        ),
        (
            session,
            PullRequestProposal(
                BranchTarget(target.repository, "different"),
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


@pytest.mark.parametrize("explicit_deny", [False, True])
async def test_existing_branch_promotion_requires_approval_and_respects_policy(
    explicit_deny: bool,
) -> None:
    repository = "example/one"
    session = Session(
        SessionId("s"),
        EnvironmentId("e"),
        EnvironmentSpec("Test", "local", (RepositorySource(repository),)),
        None,
        "",
        policy='[repositories."example/one"]\npush.other="deny"'
        if explicit_deny
        else "",
    )
    sessions = create_autospec(SessionRepository, instance=True)
    sessions.get.return_value = session

    async def save(updated: Session) -> None:
        sessions.get.return_value = updated

    sessions.save.side_effect = save
    transaction = create_autospec(TransactionScope, instance=True)
    transaction.return_value = nullcontext()
    observed: list[str] = []
    inbox = InMemoryPublicationConfirmationInbox()
    approvals = PublicationAuthorizationService(
        inbox, sessions, ManagedTargetService(sessions, transaction)
    )

    async def respond() -> None:
        waiting = inbox.pending(session.id)
        assert len(waiting) == 1
        pending = waiting[0]
        observed.append(pending.proposal.scope.action)
        assert approvals.decide(session.id, pending.id, "once")

    target = BranchTarget(repository, "existing")
    proposal = PushProposal(target, "a" * 40)
    task = asyncio.create_task(approvals.authorize(session.id, RunId("r"), proposal))
    await asyncio.sleep(0)
    if explicit_deny:
        assert not await task
        sessions.save.assert_not_awaited()
        assert observed == []
        return
    await respond()
    await asyncio.sleep(0)
    assert sessions.get.return_value.manages(target)
    await respond()
    assert await task
    assert observed == ["manage_branch", "push"]
