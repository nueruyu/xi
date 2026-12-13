from collections.abc import Callable

from ...application.publication import PublicationDiff
from ...domain.publication import PublicationProposal
from ...domain.run import RunId
from ._workspace import GitWorkspace

_DIFF_TIMEOUT_SECONDS = 30
_MAX_REVIEW_DIFF_BYTES = 1024 * 1024


class WorkspacePublicationDiffReader:
    def __init__(self, workspace: Callable[[RunId], GitWorkspace]) -> None:
        self._workspace = workspace

    async def read(
        self, run_id: RunId, proposal: PublicationProposal
    ) -> PublicationDiff:
        workspace = self._workspace(run_id)
        repo = await workspace.repository(proposal.target.repository)
        result = await workspace.sandbox.execute(
            (
                "git",
                "--no-replace-objects",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                repo.base,
                proposal.commit,
                "--",
            ),
            cwd=repo.guest_path,
            timeout=_DIFF_TIMEOUT_SECONDS,
            max_output_bytes=_MAX_REVIEW_DIFF_BYTES,
        )
        if result.exit_code:
            raise RuntimeError("Git could not read the proposed commit.")
        return PublicationDiff(
            repo.base, result.stdout.decode("utf-8", errors="replace")
        )
