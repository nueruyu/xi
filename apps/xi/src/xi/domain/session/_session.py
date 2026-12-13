from dataclasses import dataclass, replace
from datetime import UTC, datetime

from .._ids import RunId, SessionId
from ..environment import EnvironmentId, EnvironmentSpec
from ..environment_config import (
    EnvironmentConfig,
    WebResearchPolicy,
    resolve_web_research,
)
from ..exceptions import ConflictError
from ..repository_access import (
    Decision,
    RepositoryOperation,
    RepositoryPermission,
    RepositoryPolicy,
)
from ._managed_targets import ManagedBranch, ManagedPullRequest, ManagedTarget

SESSION_TITLE_LIMIT = 200


def session_branch_name(session_id: str) -> str:
    return f"xi/session-{session_id}"


@dataclass(frozen=True, slots=True)
class Session:
    id: SessionId
    environment_id: EnvironmentId
    environment: EnvironmentSpec
    title: str | None
    created_at: str
    deleting: bool = False
    active_run_id: RunId | None = None

    policy: str = ""
    updated_at: str = ""
    managed_targets: tuple[ManagedTarget, ...] | None = None

    def __post_init__(self) -> None:
        if not self.updated_at:
            object.__setattr__(self, "updated_at", self.created_at)
        if self.managed_targets is None:
            object.__setattr__(
                self,
                "managed_targets",
                tuple(
                    ManagedBranch(repo.slug, session_branch_name(self.id.value))
                    for repo in self.environment.repositories
                ),
            )

    def record_activity(self) -> "Session":
        return replace(self, updated_at=datetime.now(UTC).isoformat())

    @property
    def config(self) -> EnvironmentConfig:
        return EnvironmentConfig.parse(
            self.policy, [repo.slug for repo in self.environment.repositories]
        )

    @property
    def https_hosts(self) -> tuple[str, ...]:
        return self.config.network.allowed_hosts(self.environment.https_hosts)

    @property
    def web_research(self) -> WebResearchPolicy:
        return resolve_web_research(self.environment.config, self.config).effective

    def with_policy(self, text: str) -> "Session":
        self.require_open()
        updated = replace(self, policy=text)
        updated.config.network.allowed_hosts(self.environment.https_hosts)
        return updated.record_activity() if text != self.policy else self

    def manages(self, target: ManagedTarget) -> bool:
        return target in (self.managed_targets or ())

    def with_managed_target(self, target: ManagedTarget, *, managed: bool) -> "Session":
        self.require_open()
        if target.repository not in {
            repo.slug for repo in self.environment.repositories
        }:
            raise ValueError("Repository is not registered for this session.")
        targets = self.managed_targets or ()
        if managed == self.manages(target):
            return self
        updated = (
            (*targets, target)
            if managed
            else tuple(item for item in targets if item != target)
        )
        return replace(self, managed_targets=updated).record_activity()

    def promote_managed_target(self, target: ManagedTarget) -> "Session | None":
        if self.deleting:
            return None
        if self.manages(target):
            return self
        branch = target.branch if isinstance(target, ManagedBranch) else ""
        number = target.number if isinstance(target, ManagedPullRequest) else None
        action: RepositoryOperation = (
            "push" if isinstance(target, ManagedBranch) else "pull_request_update"
        )
        permission = self.repository_permission(
            target.repository, action, branch, number=number
        )
        if not permission.may_promote:
            return None
        promoted = self.with_managed_target(target, managed=True)
        if (
            promoted.repository_decision(
                target.repository, action, branch, number=number
            )
            == "deny"
        ):
            return None
        return promoted

    def repository_decision(
        self,
        repository: str,
        action: RepositoryOperation,
        branch: str,
        *,
        number: int | None = None,
        creating_branch: bool = False,
    ) -> Decision | None:
        return self.repository_permission(
            repository,
            action,
            branch,
            number=number,
            creating_branch=creating_branch,
        ).decision

    def repository_permission(
        self,
        repository: str,
        action: RepositoryOperation,
        branch: str,
        *,
        number: int | None = None,
        creating_branch: bool = False,
    ) -> RepositoryPermission:
        managed = False
        if action == "push" and branch:
            managed = self.manages(ManagedBranch(repository, branch))
        elif action == "pull_request_update" and number is not None:
            managed = self.manages(ManagedPullRequest(repository, number))
        return RepositoryPolicy.resolve_permission(
            repository,
            action,
            managed=managed,
            creating_branch=creating_branch,
            repositories=[repo.slug for repo in self.environment.repositories],
            policies=(
                self.config.repositories,
                self.environment.config.repositories,
            ),
        )

    def require_open(self) -> None:
        if self.deleting:
            raise ConflictError("The session is deleting.")

    def rename(self, title: str) -> "Session":
        self.require_open()
        title = title.strip()
        if not title or len(title) > SESSION_TITLE_LIMIT:
            raise ValueError(
                f"Enter a session title of 1 to {SESSION_TITLE_LIMIT} characters."
            )
        if title == self.title:
            return self
        return replace(self, title=title).record_activity()

    def reserve_workspace(self, run_id: RunId) -> "Session":
        self.require_open()
        if self.active_run_id is not None:
            raise ConflictError("A run already uses the session workspace.")
        return replace(self, active_run_id=run_id).record_activity()

    def release_workspace(self, run_id: RunId) -> "Session":
        if self.active_run_id != run_id:
            raise ConflictError("This run does not hold the session workspace.")
        return replace(self, active_run_id=None).record_activity()

    def begin_deletion(self, *, has_queued_runs: bool) -> "Session":
        if has_queued_runs or self.active_run_id is not None:
            raise ConflictError("Wait for the active run to finish before deleting.")
        return replace(self, deleting=True)
