from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ....domain.exceptions import ConflictError
from ....domain.publication import MetadataProposal, PublicationProposal
from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._authorization_service import PublicationAuthorizationService
from .._dto import PublicationDiffDTO


@dataclass(frozen=True, slots=True)
class PublicationDiff:
    base_commit: str
    patch: str


ReadPublicationDiff = Callable[[RunId, PublicationProposal], Awaitable[PublicationDiff]]


class GetPublicationDiff:
    def __init__(
        self,
        authorization: PublicationAuthorizationService,
        read_diff: ReadPublicationDiff,
    ) -> None:
        self._authorization = authorization
        self._read_diff = read_diff

    async def execute(self, session_id: str, approval_id: str) -> PublicationDiffDTO:
        confirmation = next(
            (
                item
                for item in self._authorization.state(SessionId(session_id)).pending
                if item.id == approval_id
            ),
            None,
        )
        if confirmation is None:
            raise NotFoundError("This publication request is no longer pending.")
        proposal = confirmation.proposal
        if isinstance(proposal, MetadataProposal) and proposal.merge_preview:
            preview = proposal.merge_preview
            return PublicationDiffDTO(
                base_commit=preview.base_commit,
                commit=preview.head_commit,
                patch=preview.patch,
            )
        if not confirmation.proposal.commit:
            raise ConflictError("Reading a repository has no proposed commit.")
        try:
            diff = await self._read_diff(confirmation.run_id, confirmation.proposal)
        except (RuntimeError, ValueError) as error:
            raise ConflictError(
                "The commit diff is unavailable. The request may have ended or the diff may be too large."
            ) from error
        return PublicationDiffDTO(
            base_commit=diff.base_commit,
            commit=confirmation.proposal.commit,
            patch=diff.patch,
        )
