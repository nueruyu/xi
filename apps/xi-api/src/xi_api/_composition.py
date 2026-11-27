import os
from dataclasses import dataclass
from functools import cached_property, partial
from pathlib import Path

from xi_core.application import environments, run, sessions
from xi_core.infrastructure.github import GitHubPullRequests
from xi_core.infrastructure.microsandbox import MicrosandboxWorkspaces
from xi_core.infrastructure.pydantic_agent import (
    PydanticCodingAgent,
    PydanticStepHistory,
)
from xi_core.infrastructure.runtime import (
    InMemoryPublicationApprovals,
)
from xi_core.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqlitePublicationResults,
    SqliteRuns,
    SqliteSessionQueries,
    SqliteSessions,
    SqliteTransactionScope,
    record_observation,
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
        workspaces: sessions.WorkspaceRemoval | None = None,
        agent: run.CodingAgent | None = None,
        history: sessions.ModelHistoryRemoval | None = None,
    ) -> None:
        self.settings = settings
        self._workspaces = workspaces
        self._agent = agent
        self._history = history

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
    def session_queries(self) -> SqliteSessionQueries:
        return SqliteSessionQueries(self.database)

    @cached_property
    def runtime(self) -> MicrosandboxWorkspaces:
        return MicrosandboxWorkspaces(
            self.settings.data / "workspaces",
            author_name=self.settings.author_name,
            author_email=self.settings.author_email,
        )

    @cached_property
    def step_history(self) -> PydanticStepHistory:
        return PydanticStepHistory(self.settings.data / "history")

    @cached_property
    def publication_results(self) -> SqlitePublicationResults:
        return SqlitePublicationResults(self.database)

    @cached_property
    def approvals(self) -> InMemoryPublicationApprovals:
        return InMemoryPublicationApprovals()

    @cached_property
    def get_publication_approvals(self) -> run.GetPublicationApprovals:
        return run.GetPublicationApprovals(self.session_repository, self.approvals)

    @cached_property
    def decide_publication(self) -> run.DecidePublication:
        return run.DecidePublication(self.approvals)

    @cached_property
    def revoke_publication(self) -> run.RevokePublication:
        return run.RevokePublication(self.session_repository, self.approvals)

    @cached_property
    def coding_agent(self) -> run.CodingAgent:
        if self._agent is not None:
            return self._agent
        return PydanticCodingAgent(
            self.runtime,
            GitHubPullRequests(),
            self.step_history,
            self.settings.model,
        )

    @cached_property
    def save_environment(self) -> environments.SaveEnvironment:
        return environments.SaveEnvironment(
            self.environment_repository, self.transaction_scope
        )

    @cached_property
    def list_environments(self) -> environments.ListEnvironments:
        return environments.ListEnvironments(self.environment_repository)

    @cached_property
    def create_session(self) -> sessions.CreateSession:
        return sessions.CreateSession(
            self.environment_repository,
            self.session_repository,
            self.transaction_scope,
        )

    @cached_property
    def list_sessions(self) -> sessions.ListSessions:
        return sessions.ListSessions(self.session_queries)

    @cached_property
    def get_session(self) -> sessions.GetSession:
        return sessions.GetSession(self.session_queries)

    @cached_property
    def list_session_events(self) -> sessions.ListSessionEvents:
        return sessions.ListSessionEvents(self.session_queries, self.session_repository)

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
    def delete_session(self) -> sessions.DeleteSession:
        return sessions.DeleteSession(
            self.session_repository,
            self.run_repository,
            self.runtime if self._workspaces is None else self._workspaces,
            self.step_history if self._history is None else self._history,
            self.approvals,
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
            self.approvals,
            self.publication_results,
            self.transaction_scope,
        )

    @cached_property
    def finish_run(self) -> run.FinishRun:
        return run.FinishRun(
            self.session_repository, self.run_repository, self.transaction_scope
        )
