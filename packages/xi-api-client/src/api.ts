import type { components, paths } from './schema.js'
import type { SessionEventHandlers } from './session-event-stream.js'

export type ApiSchemas = components['schemas']

type GetQuery<Path extends keyof paths> = NonNullable<paths[Path]['get']>['parameters']['query']

export type GetConversationQuery = GetQuery<'/api/sessions/{session_id}/conversation'>
export type ArchivedActivityQuery = GetQuery<'/api/sessions/{session_id}/archived-activity'>
export type ListSessionRunsQuery = GetQuery<'/api/sessions/{session_id}/runs'>
export type GetRunHistoryQuery = GetQuery<'/api/sessions/{session_id}/run-history'>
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
  listSessionRuns(
    id: string,
    query?: ListSessionRunsQuery,
  ): Promise<ApiSchemas['ListSessionRunsResponse']>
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
  getConversation(
    id: string,
    query?: GetConversationQuery,
  ): Promise<ApiSchemas['GetConversationResponse']>
  getSessionSearchIndex(id: string): Promise<ApiSchemas['SessionHistoryIndexResponse']>
  getSessionChangesIndex(id: string): Promise<ApiSchemas['SessionHistoryIndexResponse']>
  getSessionRunIndex(id: string): Promise<ApiSchemas['SessionRunIndexResponse']>
  getRunHistory(
    id: string,
    query?: GetRunHistoryQuery,
  ): Promise<ApiSchemas['GetRunHistoryResponse']>
  listActivity(
    id: string,
    query?: ListActivityQuery,
  ): Promise<ApiSchemas['ListSessionEventsResponse']>
  readArchivedActivity(
    id: string,
    query: ArchivedActivityQuery,
  ): Promise<ApiSchemas['RunHistoryPageResponse']>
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
}

export interface XiApi {
  readonly environments: EnvironmentApi
  readonly environmentConfig: EnvironmentConfigApi
  readonly sessions: SessionApi
  readonly history: SessionHistoryApi
  readonly runs: RunApi
  readonly publications: PublicationApi
}
