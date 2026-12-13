import type { components, paths } from './schema.js'
import type { SessionEventHandlers } from './session-event-stream.js'

export type ApiSchemas = components['schemas']

type GetQuery<Path extends keyof paths> = NonNullable<paths[Path]['get']>['parameters']['query']

export type GetRunPageQuery = GetQuery<'/api/sessions/{session_id}/run-page'>
export type GetRunEventPageQuery = GetQuery<'/api/sessions/{session_id}/run-event-page'>
export type ListActivityQuery = GetQuery<'/api/sessions/{session_id}/activity'>
export type ToolActivityQuery = GetQuery<'/api/sessions/{session_id}/runs/{run_id}/tools'>
export type MessageBodiesQuery = GetQuery<'/api/sessions/{session_id}/message-bodies'>
export type MessageCharactersQuery = GetQuery<'/api/sessions/{session_id}/message-characters'>
export type StreamEventsQuery = GetQuery<'/api/sessions/{session_id}/events'>

export interface EnvironmentApi {
  listEnvironments(): Promise<ApiSchemas['EnvironmentList']>
  createEnvironment(body: ApiSchemas['EnvironmentWrite']): Promise<ApiSchemas['EnvironmentResult']>
  updateEnvironment(
    id: string,
    body: ApiSchemas['EnvironmentWrite'],
  ): Promise<ApiSchemas['EnvironmentResult']>
}

export interface SessionApi {
  listSessions(): Promise<ApiSchemas['ListSessionsResponse']>
  getSessionSummary(id: string): Promise<ApiSchemas['SessionSummaryDTO'] | null>
  createSession(
    body: ApiSchemas['CreateSessionRequest'],
  ): Promise<ApiSchemas['CreateSessionResponse']>
  renameSession(
    id: string,
    body: ApiSchemas['RenameSessionRequest'],
  ): Promise<ApiSchemas['SessionDTO']>
  deleteSession(id: string): Promise<void>
}

export interface EnvironmentConfigApi {
  getSessionConfig(id: string): Promise<ApiSchemas['SessionPolicyDTO']>
  saveSessionConfig(
    id: string,
    body: ApiSchemas['SaveSessionPolicyRequest'],
  ): Promise<ApiSchemas['SessionPolicyDTO']>
  previewEnvironmentConfig(
    body: ApiSchemas['PreviewEnvironmentConfigRequest'],
  ): Promise<ApiSchemas['EnvironmentConfigPreviewResponse']>
  previewSessionConfig(
    id: string,
    body: ApiSchemas['PreviewSessionConfigRequest'],
  ): Promise<ApiSchemas['EnvironmentConfigPreviewResponse']>
}

export interface RunApi {
  listModelProfiles(): Promise<ApiSchemas['CodingModelProfileDTO'][]>
  getSessionRun(id: string, runId: string): Promise<ApiSchemas['RunDTO']>
  sendMessage(
    id: string,
    body: ApiSchemas['SendMessageRequest'],
  ): Promise<ApiSchemas['SendMessageResponse']>
  sendFollowUp(id: string, runId: string, body: ApiSchemas['SendFollowUpRequest']): Promise<void>
  stopRun(id: string, runId: string): Promise<void>
  cancelQueuedRun(id: string, runId: string): Promise<void>
}

export interface SessionHistoryApi {
  getSession(id: string): Promise<ApiSchemas['GetSessionResponse']>
  getRunPage(id: string, query?: GetRunPageQuery): Promise<ApiSchemas['GetRunPageResponse']>
  getSearchableMessages(id: string): Promise<ApiSchemas['SearchableMessagesResponse']>
  getSessionChanges(id: string): Promise<ApiSchemas['SessionChangesResponse']>
  getRunList(id: string): Promise<ApiSchemas['RunListResponse']>
  getRunEventPage(
    id: string,
    query?: GetRunEventPageQuery,
  ): Promise<ApiSchemas['GetRunEventPageResponse']>
  listActivity(
    id: string,
    query?: ListActivityQuery,
  ): Promise<ApiSchemas['ListSessionEventsResponse']>
  getToolActivity(
    id: string,
    runId: string,
    query: ToolActivityQuery,
  ): Promise<ApiSchemas['ListSessionEventsResponse']>
  getInstructionText(
    id: string,
    body: ApiSchemas['InstructionTextRequest'],
  ): Promise<Record<string, string | null>>
  getMessageCharacters(
    id: string,
    query: MessageCharactersQuery,
  ): Promise<Record<number, string | null>>
  getMessageBodies(id: string, query: MessageBodiesQuery): Promise<Record<number, string>>
  getEvent(id: string, eventId: number): Promise<ApiSchemas['SessionTimelineEntryDTO']>
  getToolExecution(id: string, executionId: string): Promise<ApiSchemas['ToolExecutionResponse']>
  getPatch(id: string, eventId: number): Promise<string>
  streamEvents(id: string, query: StreamEventsQuery, handlers: SessionEventHandlers): () => void
}

export interface PublicationApi {
  publicationApprovals(id: string): Promise<ApiSchemas['PublicationApprovalsDTO']>
  publicationDiff(id: string, approvalId: string): Promise<ApiSchemas['PublicationDiffDTO']>
  decidePublication(
    id: string,
    approvalId: string,
    body: ApiSchemas['DecidePublicationRequest'],
  ): Promise<void>
  revokePublication(id: string, body: ApiSchemas['PublicationScopeDTO']): Promise<void>
  setManagedTarget(id: string, body: ApiSchemas['SetManagedTargetRequest']): Promise<void>
}

export interface XiApi {
  readonly environments: EnvironmentApi
  readonly environmentConfig: EnvironmentConfigApi
  readonly sessions: SessionApi
  readonly history: SessionHistoryApi
  readonly runs: RunApi
  readonly publications: PublicationApi
}
