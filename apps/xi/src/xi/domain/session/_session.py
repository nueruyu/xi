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
from ..repository_access import Decision, RepositoryOperation, RepositoryPolicy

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

    def __post_init__(self) -> None:
        if not self.updated_at:
            object.__setattr__(self, "updated_at", self.created_at)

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

    def repository_decision(
        self, repository: str, action: RepositoryOperation, branch: str
    ) -> Decision | None:
        return RepositoryPolicy.resolve(
            repository,
            action,
            session_branch=branch == session_branch_name(self.id.value),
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
        return (
            replace(self, title=title).record_activity() if title != self.title else self
        )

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
