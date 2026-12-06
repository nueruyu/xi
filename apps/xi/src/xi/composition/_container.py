import os
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from functools import cached_property, partial
from pathlib import Path

from xi_config import (
    DEFAULT_CODING_MODEL,
    ModelProfile,
    ModelProfiles,
)
from xi_github import GitHubApp, GitHubPullRequests, parse_repository
from xi_sandbox.guest_bridge import Handler

from ..application import (
    environment,
    environment_config,
    history,
    publication,
    run,
    session,
    session_job,
    tool_execution,
    workspace,
)
from ..domain.environment import RepositorySource
from ..domain.environment_config import WebResearchPolicy
from ..domain.run import RunId, RunStatus
from ..domain.session import Session, SessionId
from ..domain.session_job import JobOutcome, RunExecution, RunSummarization, SessionJob
from ..infrastructure.agent_context import (
    AgentContextService,
    PydanticRunSummarizer,
    RunSummaryInference,
    context_budget,
)
from ..infrastructure.environment_config import TomlConfigDocumentEditor
from ..infrastructure.pydantic_agent import (
    CodingTools,
    PydanticCodingAgent,
    PydanticStepHistory,
    coding_model_settings,
)
from ..infrastructure.python_tools import package_trust_environment
from ..infrastructure.runtime import (
    InMemoryPublicationConfirmationInbox,
    InMemorySessionJobQueue,
    InMemorySessionJobRepository,
    InMemoryToolExecutionRepository,
)
from ..infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteHistoryQueryService,
    SqliteInstructionSubmissions,
    SqliteRunHistory,
    SqliteRunHistoryQueryService,
    SqliteRunQueryService,
    SqliteRuns,
    SqliteSessionQueryService,
    SqliteSessions,
    SqliteTransactionRunner,
    SqliteTransactionScope,
    record_observation,
    record_publication,
)
from ..infrastructure.tool_execution import (
    AsyncioToolExecutionRuntime,
    RunHistoryToolExecutionRecorder,
    ToolExecutionScope,
)
from ..infrastructure.tool_output import FileToolOutputStore
from ..infrastructure.workbench import (
    GitHubPublicationGateway,
    GitWorkspace,
    MicrosandboxWorkspaces,
    WorkbenchSetup,
    WorkspaceChangeObserver,
    WorkspaceCommandExecutor,
    WorkspaceRepositoryOperations,
)
from ..infrastructure.xic import XicRequestHandler
from ._session_event_feed import SessionEventFeed

_DEFAULT_CONFIG_FILE = "xi.toml"
_RUN_JOB_OUTCOMES: dict[RunStatus, JobOutcome] = {
    "completed": "completed",
    "failed": "failed",
    "stopped": "cancelled",
    "cancelled": "cancelled",
    "interrupted": "interrupted",
}


@dataclass(frozen=True, slots=True)
class Settings:
    data: Path
    model_profiles: ModelProfiles = field(default_factory=ModelProfiles.from_legacy)
    author_name: str = "xi"
    author_email: str = "xi@localhost"
    github_app_client_id: str | None = None
    github_app_private_key: Path | None = None

    @classmethod
    def from_environment(cls) -> "Settings":
        key_file = os.getenv("XI_GITHUB_APP_PRIVATE_KEY_FILE")
        config_file = os.getenv("XI_CONFIG_FILE")
        path = Path(config_file or _DEFAULT_CONFIG_FILE).expanduser()
        profiles = (
            ModelProfiles.load(path)
            if config_file or path.exists()
            else ModelProfiles.from_legacy(
                os.getenv("XI_MODEL", DEFAULT_CODING_MODEL),
                os.getenv("XI_REASONING_EFFORT", "").strip() or None,
            )
        )
        return cls(
            data=Path(os.getenv("XI_DATA_DIR", ".local/xi")).expanduser().resolve(),
            model_profiles=profiles,
            author_name=os.getenv("XI_GIT_NAME", "xi"),
            author_email=os.getenv("XI_GIT_EMAIL", "xi@localhost"),
            github_app_client_id=os.getenv("XI_GITHUB_APP_CLIENT_ID"),
            github_app_private_key=Path(key_file).expanduser() if key_file else None,
        )


class AppContainer:
    def __init__(
        self,
        settings: Settings,
        *,
        delete_workspace: Callable[[SessionId], Awaitable[None]] | None = None,
        agent: run.CodingAgent | None = None,
        summary_inference: RunSummaryInference | None = None,
        delete_model_history: Callable[[SessionId], Awaitable[None]] | None = None,
        read_publication_diff: publication.ReadPublicationDiff | None = None,
        open_workspace: Callable[[RunId, Session], AbstractAsyncContextManager[None]]
        | None = None,
    ) -> None:
        self.settings = settings
        self._delete_workspace = delete_workspace
        self._agent = agent
        self._summary_inference = summary_inference
        self._open_workspace = open_workspace
        self._read_publication_diff = read_publication_diff
        self._delete_model_history = delete_model_history

    @cached_property
    def event_feed(self) -> SessionEventFeed:
        return SessionEventFeed()

    @cached_property
    def database(self) -> SqliteDatabase:
        return SqliteDatabase(
            self.settings.data / "xi.sqlite3",
            on_commit=self.event_feed.history_committed,
        )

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
    def instruction_submissions(self) -> SqliteInstructionSubmissions:
        return SqliteInstructionSubmissions(self.database)

    @cached_property
    def run_repository(self) -> SqliteRuns:
        return SqliteRuns(self.database)

    @cached_property
    def record_observation(self) -> run.RecordObservation:
        return partial(record_observation, self.database)

    @cached_property
    def session_query_service(self) -> SqliteSessionQueryService:
        return SqliteSessionQueryService(self.database, CodingTools.detail_formats)

    @cached_property
    def history_query_service(self) -> SqliteHistoryQueryService:
        return SqliteHistoryQueryService(self.database, CodingTools.detail_formats)

    @cached_property
    def run_history(self) -> SqliteRunHistory:
        return SqliteRunHistory(self.database, self.tool_output)

    @cached_property
    def run_history_query_service(self) -> SqliteRunHistoryQueryService:
        return SqliteRunHistoryQueryService(self.run_history)

    @cached_property
    def run_query_service(self) -> SqliteRunQueryService:
        return SqliteRunQueryService(self.database)

    @cached_property
    def workspaces(self) -> MicrosandboxWorkspaces[GitWorkspace]:
        return MicrosandboxWorkspaces(
            self.settings.data / "workspaces",
            WorkbenchSetup(
                author_name=self.settings.author_name,
                author_email=self.settings.author_email,
                authorization=self.publication_authorization,
                xic=self._xic,
                github_token=GitHubApp(
                    self.settings.github_app_client_id,
                    self.settings.github_app_private_key,
                ).token,
            ).open,
            https_environment=package_trust_environment,
        )

    @cached_property
    def step_history(self) -> PydanticStepHistory:
        return PydanticStepHistory(self.settings.data / "history")

    @cached_property
    def record_publication(self) -> publication.RecordPublication:
        return partial(record_publication, self.database)

    @cached_property
    def publication_authorization(self) -> publication.PublicationAuthorizationService:
        async def on_pending(run_id: RunId) -> None:
            await self.run_observations.record(run_id, run.ApprovalRequested())

        return publication.PublicationAuthorizationService(
            InMemoryPublicationConfirmationInbox(on_pending), self.session_repository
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
    def open_workspace(
        self,
    ) -> Callable[[RunId, Session], AbstractAsyncContextManager[None]]:
        if self._open_workspace is not None:
            return self._open_workspace
        return WorkspaceChangeObserver(
            self.workspaces.attach, self.run_observations.record
        ).open

    @cached_property
    def run_observations(self) -> run.RunObservationService:
        return run.RunObservationService(
            self.record_observation, self.transaction_scope
        )

    @cached_property
    def list_pending_instructions(self) -> run.ListPendingInstructions:
        return run.ListPendingInstructions(self.run_query_service.pending_instructions)

    @cached_property
    def acknowledge_instruction_delivery(self) -> run.AcknowledgeInstructionDelivery:
        return run.AcknowledgeInstructionDelivery(
            self.run_repository, self.transaction_scope
        )

    @cached_property
    def tool_output(self) -> FileToolOutputStore:
        return FileToolOutputStore(self.settings.data / "outputs")

    @cached_property
    def execute_workspace_command(self) -> workspace.ExecuteWorkspaceCommand:
        return workspace.ExecuteWorkspaceCommand(
            self.run_repository,
            WorkspaceCommandExecutor(self.workspaces.attached, self.tool_output),
        )

    @cached_property
    def repository_operations(self) -> WorkspaceRepositoryOperations:
        return WorkspaceRepositoryOperations(self.workspaces.attached)

    @cached_property
    def commit_changes(self) -> workspace.CommitChanges:
        return workspace.CommitChanges(
            self.repository_operations, self.run_observations.record
        )

    @cached_property
    def publication_gateway(self) -> GitHubPublicationGateway:
        return GitHubPublicationGateway(self.workspaces.attached, GitHubPullRequests())

    @cached_property
    def get_publication_diff(self) -> publication.GetPublicationDiff:
        return publication.GetPublicationDiff(
            self.publication_authorization,
            self._read_publication_diff or self.publication_gateway.review_diff,
        )

    @cached_property
    def publish_changes(self) -> publication.PublishChanges:
        return publication.PublishChanges(
            self.run_repository,
            self.publication_gateway,
            self.publication_authorization,
            self.record_publication,
            self.transaction_scope,
        )

    def _xic(self, run_id: RunId, research: WebResearchPolicy) -> Handler:
        files = self.repository_operations
        return XicRequestHandler(
            run_id,
            research,
            workspace.ReadWorkspaceFile(files),
            workspace.SearchWorkspaceFiles(files),
            workspace.ApplyWorkspacePatch(files),
            workspace.ListWorkspaceFiles(files),
            workspace.ReadProjectInstructions(files),
            self.commit_changes,
            self.publish_changes,
            read_output=tool_execution.ReadToolOutput(
                self.tool_output, self.run_repository
            ),
            search_output=tool_execution.SearchToolOutput(
                self.tool_output, self.run_repository
            ),
            read_history=history.ReadRunHistory(
                self.run_repository, self.run_history_query_service
            ),
            search_history=history.SearchHistory(
                self.run_repository, self.run_history_query_service
            ),
        ).handle

    @cached_property
    def run_summarizer(self) -> run.RunSummarizer:
        profile = self.settings.model_profiles.resolve(ModelProfile.LOW)
        return PydanticRunSummarizer(
            profile.model,
            coding_model_settings(
                profile.model,
                profile.reasoning_effort,
                temperature=profile.temperature,
                max_tokens=profile.max_tokens,
            ),
            context_budget(profile),
            self.run_history,
            infer=self._summary_inference,
        )

    @cached_property
    def context_service(self) -> run.ContextService:
        profile = self.settings.model_profiles.resolve(ModelProfile.MEDIUM)
        return AgentContextService(
            self.database,
            self.run_history,
            context_budget(profile),
        )

    @cached_property
    def summarize_run(self) -> run.SummarizeRun:
        return run.SummarizeRun(
            self.run_repository,
            self.run_summarizer,
            self.transaction_scope,
        )

    @cached_property
    def coding_agent(self) -> run.CodingAgent:
        if self._agent is not None:
            return self._agent
        profile = self.settings.model_profiles.resolve(ModelProfile.MEDIUM)
        return PydanticCodingAgent(
            self.step_history,
            profile.model,
            CodingTools(
                self.execute_workspace_command,
                self.report_tool_progress,
            ).for_run,
            self.list_pending_instructions,
            self.acknowledge_instruction_delivery,
            self.run_observations.record,
            model_settings=coding_model_settings(
                profile.model,
                profile.reasoning_effort,
                temperature=profile.temperature,
                max_tokens=profile.max_tokens,
            ),
            publish_preview=self.event_feed.publish,
            submit_tool=self.submit_tool,
            list_tools=self.list_tools,
            wait_tools=self.wait_tools,
            tasks=self.tool_runtime,
        )

    @cached_property
    def save_environment(self) -> environment.SaveEnvironment:
        return environment.SaveEnvironment(
            self.environment_repository,
            self.transaction_scope,
            lambda value: RepositorySource(parse_repository(value)),
        )

    @cached_property
    def list_environments(self) -> environment.ListEnvironments:
        return environment.ListEnvironments(self.environment_repository)

    @cached_property
    def config_document_editor(self) -> environment_config.ConfigDocumentEditor:
        return TomlConfigDocumentEditor()

    @cached_property
    def preview_environment_config(self) -> environment_config.PreviewEnvironmentConfig:
        return environment_config.PreviewEnvironmentConfig(
            lambda value: RepositorySource(parse_repository(value)),
            self.config_document_editor,
        )

    @cached_property
    def preview_session_config(self) -> environment_config.PreviewSessionConfig:
        return environment_config.PreviewSessionConfig(
            self.session_repository, self.config_document_editor
        )

    @cached_property
    def get_session_config(self) -> environment_config.GetSessionConfig:
        return environment_config.GetSessionConfig(self.session_repository)

    @cached_property
    def save_session_config(self) -> environment_config.SaveSessionConfig:
        return environment_config.SaveSessionConfig(
            self.session_repository, self.transaction_scope
        )

    @cached_property
    def rename_session(self) -> session.RenameSession:
        return session.RenameSession(self.session_repository, self.transaction_scope)

    @cached_property
    def create_session(self) -> session.CreateSession:
        return session.CreateSession(
            self.environment_repository,
            self.session_repository,
            self.transaction_scope,
        )

    @cached_property
    def list_sessions(self) -> session.ListSessions:
        return session.ListSessions(
            self.session_query_service, self.publication_authorization.has_pending
        )

    @cached_property
    def get_session_run(self) -> run.GetSessionRun:
        return run.GetSessionRun(self.run_query_service)

    @cached_property
    def get_run_history(self) -> session.GetRunHistory:
        return session.GetRunHistory(self.session_query_service)

    @cached_property
    def get_session(self) -> session.GetSession:
        return session.GetSession(self.session_query_service)

    @cached_property
    def get_instruction_text(self) -> history.GetInstructionText:
        return history.GetInstructionText(self.history_query_service)

    @cached_property
    def get_message_characters(self) -> history.GetMessageCharacters:
        return history.GetMessageCharacters(self.history_query_service)

    @cached_property
    def get_message_bodies(self) -> history.GetMessageBodies:
        return history.GetMessageBodies(self.history_query_service)

    @cached_property
    def get_session_event(self) -> history.GetSessionEvent:
        return history.GetSessionEvent(self.history_query_service)

    @cached_property
    def get_session_patch(self) -> history.GetSessionPatch:
        return history.GetSessionPatch(self.history_query_service)

    @cached_property
    def list_session_runs(self) -> run.ListSessionRuns:
        return run.ListSessionRuns(self.run_query_service)

    @cached_property
    def list_session_events(self) -> history.ListSessionEvents:
        return history.ListSessionEvents(self.history_query_service)

    @property
    def read_run_history_page(self) -> history.ReadRunHistoryPage:
        return history.ReadRunHistoryPage(self.history_query_service)

    @cached_property
    def send_follow_up(self) -> run.SendFollowUp:
        return run.SendFollowUp(
            self.run_repository, self.instruction_submissions, self.transaction_scope
        )

    @cached_property
    def cancel_queued_run(self) -> run.CancelQueuedRun:
        return run.CancelQueuedRun(
            self.run_repository, self.transaction_scope, self.session_job_queue
        )

    @cached_property
    def stop_run(self) -> run.StopRun:
        return run.StopRun(
            self.run_repository,
            self.transaction_scope,
            self.session_job_queue,
        )

    @cached_property
    def send_message(self) -> run.SendMessage:
        return run.SendMessage(
            self.session_repository,
            self.run_repository,
            self.instruction_submissions,
            self.transaction_scope,
            self.session_job_queue,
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
            delete_tool_output=self.tool_output.delete,
        )

    @cached_property
    def recover_interrupted_runs(self) -> run.RecoverInterruptedRuns:
        return run.RecoverInterruptedRuns(
            self.session_repository,
            self.run_repository,
            self.transaction_scope,
            self.record_observation,
            self.run_query_service.unfinished_tool_calls,
        )

    @cached_property
    def session_job_repository(self) -> InMemorySessionJobRepository:
        return InMemorySessionJobRepository()

    @cached_property
    def session_jobs(self) -> session_job.SessionJobService:
        return session_job.SessionJobService(self.session_job_repository)

    @cached_property
    def session_job_queue(self) -> session_job.SessionJobQueue:
        return InMemorySessionJobQueue(self.session_jobs, self.database.after_commit)

    @cached_property
    def recover_session_jobs(self) -> session_job.RecoverSessionJobs:
        return session_job.RecoverSessionJobs(
            self.run_repository, self.session_job_queue, self.transaction_scope
        )

    @cached_property
    def session_job_worker(self) -> session_job.SessionJobWorker:
        async def execute_run(job: SessionJob) -> session_job.JobResult:
            status = await self.execute_run.execute(
                job.session_id, job.operation.run_id
            )
            return session_job.JobResult(_RUN_JOB_OUTCOMES[status])

        async def summarize_run(job: SessionJob) -> session_job.JobResult:
            await self.summarize_run.execute(job.session_id, job.operation.run_id)
            return session_job.JobResult("completed")

        return session_job.SessionJobWorker(
            self.session_jobs,
            {RunExecution: execute_run, RunSummarization: summarize_run},
        )

    @cached_property
    def tool_execution_repository(self) -> InMemoryToolExecutionRepository:
        return InMemoryToolExecutionRepository()

    @cached_property
    def tool_runtime(self) -> AsyncioToolExecutionRuntime:
        return AsyncioToolExecutionRuntime(self.tool_execution_repository)

    @cached_property
    def tool_execution_recorder(self) -> tool_execution.ToolExecutionRecorder:
        return RunHistoryToolExecutionRecorder(
            self.tool_execution_repository,
            self.transaction_scope,
            self.record_observation,
            self.run_repository,
        )

    @cached_property
    def run_tool_scope(self) -> run.RunToolScope:
        return ToolExecutionScope(
            self.tool_execution_repository,
            self.tool_runtime,
            self.tool_execution_recorder,
        )

    @cached_property
    def submit_tool(self) -> tool_execution.SubmitToolExecution:
        return tool_execution.SubmitToolExecution(
            self.tool_execution_repository,
            self.tool_runtime,
            self.tool_execution_recorder,
        )

    @cached_property
    def list_tools(self) -> tool_execution.ListToolExecutions:
        return tool_execution.ListToolExecutions(
            self.tool_runtime, self.tool_execution_repository
        )

    @cached_property
    def wait_tools(self) -> tool_execution.WaitForToolExecutions:
        return tool_execution.WaitForToolExecutions(
            self.tool_runtime, self.tool_execution_repository
        )

    @cached_property
    def report_tool_progress(self) -> tool_execution.ReportToolProgress:
        return tool_execution.ReportToolProgress(
            self.tool_runtime, self.tool_execution_recorder
        )

    @cached_property
    def execute_run(self) -> run.ExecuteRun:
        return run.ExecuteRun(
            self.session_repository,
            self.run_repository,
            SqliteTransactionRunner(self.transaction_scope),
            self.coding_agent,
            self.open_workspace,
            self.event_feed.workspace_opening,
            self.run_tool_scope,
            self.session_job_queue,
            self.context_service,
        )
