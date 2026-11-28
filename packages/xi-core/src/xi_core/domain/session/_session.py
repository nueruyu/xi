from dataclasses import dataclass, replace

from .._ids import RunId, SessionId
from ..environment import (
    Decision,
    EnvironmentId,
    EnvironmentSpec,
    Operation,
    RepositoryPolicy,
)
from ..exceptions import ConflictError


@dataclass(frozen=True, slots=True)
class Session:
    id: SessionId
    environment_id: EnvironmentId
    environment: EnvironmentSpec
    title: str
    created_at: str
    deleting: bool = False
    active_run_id: RunId | None = None

    repository_policy: str = ""

    def with_repository_policy(self, text: str) -> "Session":
        self.require_open()
        RepositoryPolicy.parse(
            text, [repo.slug for repo in self.environment.repositories]
        )
        return replace(self, repository_policy=text)

    def repository_decision(
        self, repository: str, action: Operation, branch: str
    ) -> Decision | None:
        slugs = [repo.slug for repo in self.environment.repositories]
        if repository not in slugs:
            return "deny"
        own = branch == f"xi/session-{self.id.value}"
        for text in (self.repository_policy, self.environment.repository_policy):
            rule = RepositoryPolicy.parse(text, slugs).decision(
                repository, action, session_branch=own
            )
            if rule is not None:
                return rule
        if action == "read":
            return "allow"
        if action == "push" and not own:
            return "deny"
        return None

    def require_open(self) -> None:
        if self.deleting:
            raise ConflictError("The session is deleting.")

    def rename(self, title: str) -> "Session":
        self.require_open()
        title = title.strip()
        if not title or len(title) > 200:
            raise ValueError("Enter a session title of 1 to 200 characters.")
        return replace(self, title=title)

    def reserve_workspace(self, run_id: RunId) -> "Session":
        self.require_open()
        if self.active_run_id is not None:
            raise ConflictError("A run already uses the session workspace.")
        return replace(self, active_run_id=run_id)

    def release_workspace(self, run_id: RunId) -> "Session":
        if self.active_run_id != run_id:
            raise ConflictError("This run does not hold the session workspace.")
        return replace(self, active_run_id=None)

    def begin_deletion(self, *, has_queued_runs: bool) -> "Session":
        if has_queued_runs or self.active_run_id is not None:
            raise ConflictError("Wait for the active run to finish before deleting.")
        return replace(self, deleting=True)
