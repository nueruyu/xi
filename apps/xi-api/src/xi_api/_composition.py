import os
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from xi_core.application import environments, sessions
from xi_core.infrastructure.github import GitHubPullRequests
from xi_core.infrastructure.microsandbox import MicrosandboxWorkspaces
from xi_core.infrastructure.pydantic_agent import PydanticCodingAgent
from xi_core.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteRunActivityLog,
    SqliteRuns,
    SqliteSessionQueries,
    SqliteSessions,
    SqliteTransactionScope,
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
        workspaces: sessions.SessionWorkspaces | None = None,
        agent: sessions.CodingAgent | None = None,
    ) -> None:
        self.settings = settings
        self._workspaces = workspaces
        self._agent = agent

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
    def run_activity_log(self) -> SqliteRunActivityLog:
        return SqliteRunActivityLog(self.database)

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
    def coding_agent(self) -> sessions.CodingAgent:
        if self._agent is not None:
            return self._agent
        return PydanticCodingAgent(
            self.runtime,
            GitHubPullRequests(),
            self.settings.data / "history",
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
    def active_runs(self) -> sessions.ActiveRunTasks:
        return sessions.ActiveRunTasks()

    @cached_property
    def send_follow_up(self) -> sessions.SendFollowUp:
        return sessions.SendFollowUp(
            self.run_repository, self.run_activity_log, self.transaction_scope
        )

    @cached_property
    def stop_run(self) -> sessions.StopRun:
        return sessions.StopRun(
            self.run_repository,
            self.run_activity_log,
            self.active_runs,
            self.transaction_scope,
        )

    @cached_property
    def send_message(self) -> sessions.SendMessage:
        return sessions.SendMessage(
            self.session_repository,
            self.run_repository,
            self.run_activity_log,
            self.transaction_scope,
        )

    @cached_property
    def delete_session(self) -> sessions.DeleteSession:
        return sessions.DeleteSession(
            self.session_repository,
            self.run_repository,
            self.runtime if self._workspaces is None else self._workspaces,
            self.coding_agent,
            self.transaction_scope,
        )

    @cached_property
    def recover_interrupted_runs(self) -> sessions.RecoverInterruptedRuns:
        return sessions.RecoverInterruptedRuns(
            self.session_repository,
            self.run_repository,
            self.run_activity_log,
            self.transaction_scope,
        )

    @cached_property
    def execute_next_run(self) -> sessions.ExecuteNextRun:
        return sessions.ExecuteNextRun(
            self.session_repository,
            self.run_repository,
            self.run_activity_log,
            self.coding_agent,
            self.active_runs,
            self.transaction_scope,
        )
