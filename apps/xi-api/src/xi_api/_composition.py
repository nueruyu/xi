import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import cached_property, partial
from pathlib import Path

from xi_core.application import environment, publication, run, session
from xi_core.domain.session import SessionId
from xi_core.infrastructure.github import GitHubPullRequests
from xi_core.infrastructure.microsandbox import MicrosandboxWorkspaces
from xi_core.infrastructure.pydantic_agent import (
    PydanticCodingAgent,
    PydanticStepHistory,
)
from xi_core.infrastructure.runtime import (
    InMemoryPublicationConfirmationInbox,
)
from xi_core.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteRuns,
    SqliteSessionQueryService,
    SqliteSessions,
    SqliteTransactionScope,
    record_observation,
    record_publication,
)


@dataclass(frozen=True, slots=True)
class Settings:
    data: Path
    model: str = "openai:gpt-5.4"
    author_name: str = "xi"
    author_email: str = "xi@localhost"

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            Path(os.getenv("XI_DATA_DIR", ".local/xi")).expanduser().resolve(),
            os.getenv("XI_MODEL", "openai:gpt-5.4"),
            os.getenv("XI_GIT_NAME", "xi"),
            os.getenv("XI_GIT_EMAIL", "xi@localhost"),
        )


class AppContainer:
    def __init__(
        self,
        settings: Settings,
        *,
        delete_workspace: Callable[[SessionId], Awaitable[None]] | None = None,
        agent: run.CodingAgent | None = None,
        delete_model_history: Callable[[SessionId], Awaitable[None]] | None = None,
    ) -> None:
        self.settings = settings
        self._delete_workspace = delete_workspace
        self._agent = agent
        self._delete_model_history = delete_model_history

    @cached_property
    def database(self) -> SqliteDatabase:
        return SqliteDatabase(self.settings.data / "xi.sqlite3")

    @cached_property
    def transaction_scope(self) -> SqliteTransactionScope:
        return SqliteTransactionScope(self.database)

    @cached_property
    def environment_repository(self) -> SqliteEnvironments:
        return SqliteEnvironments(self.database)

    @cached_property
    def session_repository(self) -> SqliteSessions:
        return SqliteSessions(self.database)

    @cached_property
    def run_repository(self) -> SqliteRuns:
        return SqliteRuns(self.database)

    @cached_property
    def record_observation(self) -> run.RecordObservation:
        return partial(record_observation, self.database)

    @cached_property
    def session_query_service(self) -> SqliteSessionQueryService:
        return SqliteSessionQueryService(self.database)

    @cached_property
    def workspaces(self) -> MicrosandboxWorkspaces:
        return MicrosandboxWorkspaces(
            self.settings.data / "workspaces",
            author_name=self.settings.author_name,
            author_email=self.settings.author_email,
        )

    @cached_property
    def step_history(self) -> PydanticStepHistory:
        return PydanticStepHistory(self.settings.data / "history")

    @cached_property
    def record_publication(self) -> publication.RecordPublication:
        return partial(record_publication, self.database)

    @cached_property
    def publication_authorization(self) -> publication.PublicationAuthorizationService:
        return publication.PublicationAuthorizationService(
            InMemoryPublicationConfirmationInbox()
        )

    @cached_property
    def get_publication_approvals(self) -> publication.GetPublicationApprovals:
        return publication.GetPublicationApprovals(
            self.session_repository, self.publication_authorization
        )

    @cached_property
    def decide_publication(self) -> publication.DecidePublication:
        return publication.DecidePublication(self.publication_authorization)

    @cached_property
    def revoke_publication(self) -> publication.RevokePublication:
        return publication.RevokePublication(
            self.session_repository, self.publication_authorization
        )

    @cached_property
    def coding_agent(self) -> run.CodingAgent:
        if self._agent is not None:
            return self._agent
        return PydanticCodingAgent(
            self.workspaces,
            GitHubPullRequests(),
            self.step_history,
            self.settings.model,
        )

    @cached_property
    def save_environment(self) -> environment.SaveEnvironment:
        return environment.SaveEnvironment(
            self.environment_repository, self.transaction_scope
        )

    @cached_property
    def list_environments(self) -> environment.ListEnvironments:
        return environment.ListEnvironments(self.environment_repository)

    @cached_property
    def create_session(self) -> session.CreateSession:
        return session.CreateSession(
            self.environment_repository,
            self.session_repository,
            self.transaction_scope,
        )

    @cached_property
    def list_sessions(self) -> session.ListSessions:
        return session.ListSessions(self.session_query_service)

    @cached_property
    def get_session(self) -> session.GetSession:
        return session.GetSession(self.session_query_service)

    @cached_property
    def list_session_events(self) -> session.ListSessionEvents:
        return session.ListSessionEvents(self.session_query_service)

    @cached_property
    def send_follow_up(self) -> run.SendFollowUp:
        return run.SendFollowUp(self.run_repository, self.transaction_scope)

    @cached_property
    def stop_run(self) -> run.StopRun:
        return run.StopRun(
            self.run_repository,
            self.transaction_scope,
        )

    @cached_property
    def send_message(self) -> run.SendMessage:
        return run.SendMessage(
            self.session_repository,
            self.run_repository,
            self.transaction_scope,
        )

    @cached_property
    def delete_session(self) -> session.DeleteSession:
        return session.DeleteSession(
            self.session_repository,
            self.run_repository,
            self._delete_workspace or self.workspaces.delete,
            self._delete_model_history or self.step_history.delete,
            self.publication_authorization.forget_session_grants,
            self.transaction_scope,
        )

    @cached_property
    def recover_interrupted_runs(self) -> run.RecoverInterruptedRuns:
        return run.RecoverInterruptedRuns(
            self.session_repository,
            self.run_repository,
            self.transaction_scope,
        )

    @cached_property
    def begin_next_run(self) -> run.BeginNextRun:
        return run.BeginNextRun(
            self.session_repository, self.run_repository, self.transaction_scope
        )

    @cached_property
    def perform_run(self) -> run.PerformRun:
        return run.PerformRun(
            self.run_repository,
            self.coding_agent,
            self.record_observation,
            self.publication_authorization,
            self.record_publication,
            self.transaction_scope,
        )

    @cached_property
    def finish_run(self) -> run.FinishRun:
        return run.FinishRun(
            self.session_repository, self.run_repository, self.transaction_scope
        )
