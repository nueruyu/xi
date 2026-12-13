import type {
  ApiSchemas,
  EnvironmentApi,
  EnvironmentConfigApi,
  GetRunPageQuery,
  GetRunEventPageQuery,
  ListActivityQuery,
  MessageBodiesQuery,
  MessageCharactersQuery,
  PublicationApi,
  RunApi,
  SessionApi,
  SessionHistoryApi,
  StreamEventsQuery,
  ToolActivityQuery,
  XiApi,
} from './api.js'
import { apiUrl, checkedResponse } from './http.js'
import type { paths } from './schema.js'
import { openSessionEventStream, type SessionEventHandlers } from './session-event-stream.js'

type Method = 'get' | 'post' | 'put' | 'patch' | 'delete'
type PathFor<M extends Method> = {
  [P in keyof paths]: paths[P][M] extends undefined ? never : P
}[keyof paths]

type JsonBody<O> = O extends { requestBody: { content: { 'application/json': infer Body } } }
  ? { body: Body }
  : { body?: never }

type Options<O> = O extends { parameters: infer Parameters }
  ? Pick<Parameters, Extract<keyof Parameters, 'path' | 'query'>> & JsonBody<O>
  : never

type JsonResult<O> = O extends { responses: infer Responses }
  ? {
      [Status in keyof Responses & (200 | 201 | 202)]: Responses[Status] extends {
        content: { 'application/json': infer Body }
      }
        ? Body
        : never
    }[keyof Responses & (200 | 201 | 202)]
  : never

type RequestOptions = { path?: object; query?: object; body?: unknown }

export interface HttpXiApiOptions {
  /** API server URL without the /api suffix. Defaults to the current origin. */
  baseUrl?: string
  fetch?: typeof fetch
}

class HttpXiApi
  implements
    EnvironmentApi,
    EnvironmentConfigApi,
    SessionApi,
    SessionHistoryApi,
    RunApi,
    PublicationApi
{
  private readonly baseUrl: string
  private readonly fetcher: typeof fetch

  constructor({ baseUrl = '', fetch: fetcher }: HttpXiApiOptions = {}) {
    this.baseUrl = baseUrl.replace(/\/$/, '')
    this.fetcher = fetcher ?? ((url, options) => fetch(url, options))
  }

  private async read<M extends Method, P extends PathFor<M>>(
    method: M,
    path: P,
    options: Options<paths[P][M]>,
  ): Promise<JsonResult<paths[P][M]>> {
    const response = await this.request(method, path, options)
    return response.json()
  }

  private request<M extends Method, P extends PathFor<M>>(
    method: M,
    path: P,
    options: Options<paths[P][M]>,
  ): Promise<Response> {
    const { path: params, query, body }: RequestOptions = options
    const url = apiUrl(this.baseUrl, path, params, query)
    return checkedResponse(this.fetcher, url, method.toUpperCase(), body)
  }

  listEnvironments() {
    return this.read('get', '/api/environments', {})
  }

  listModelProfiles() {
    return this.read('get', '/api/model-profiles', {})
  }

  createEnvironment(body: ApiSchemas['EnvironmentWrite']) {
    return this.read('post', '/api/environments', { body })
  }

  updateEnvironment(environmentId: string, body: ApiSchemas['EnvironmentWrite']) {
    return this.read('put', '/api/environments/{environment_id}', {
      path: { environment_id: environmentId },
      body,
    })
  }

  listSessions() {
    return this.read('get', '/api/sessions', {})
  }

  createSession(body: ApiSchemas['CreateSessionRequest']) {
    return this.read('post', '/api/sessions', { body })
  }

  getSession(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}', {
      path: { session_id: sessionId },
    })
  }

  getRunPage(sessionId: string, query?: GetRunPageQuery) {
    return this.read('get', '/api/sessions/{session_id}/run-page', {
      path: { session_id: sessionId },
      query,
    })
  }

  getSearchableMessages(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}/searchable-messages', {
      path: { session_id: sessionId },
    })
  }

  getSessionChanges(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}/changes', {
      path: { session_id: sessionId },
    })
  }

  getRunList(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}/run-list', {
      path: { session_id: sessionId },
    })
  }

  getSessionSummary(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}/summary', {
      path: { session_id: sessionId },
    })
  }

  renameSession(sessionId: string, body: ApiSchemas['RenameSessionRequest']) {
    return this.read('patch', '/api/sessions/{session_id}', {
      path: { session_id: sessionId },
      body,
    })
  }

  async deleteSession(sessionId: string) {
    await this.request('delete', '/api/sessions/{session_id}', { path: { session_id: sessionId } })
  }

  getSessionConfig(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}/environment-policy', {
      path: { session_id: sessionId },
    })
  }

  saveSessionConfig(sessionId: string, body: ApiSchemas['SaveSessionPolicyRequest']) {
    return this.read('put', '/api/sessions/{session_id}/environment-policy', {
      path: { session_id: sessionId },
      body,
    })
  }

  previewEnvironmentConfig(body: ApiSchemas['PreviewEnvironmentConfigRequest']) {
    return this.read('post', '/api/environments/config/preview', { body })
  }

  previewSessionConfig(sessionId: string, body: ApiSchemas['PreviewSessionConfigRequest']) {
    return this.read('post', '/api/sessions/{session_id}/environment-config/preview', {
      path: { session_id: sessionId },
      body,
    })
  }

  getSessionRun(sessionId: string, runId: string) {
    return this.read('get', '/api/sessions/{session_id}/runs/{run_id}', {
      path: { session_id: sessionId, run_id: runId },
    })
  }

  getRunEventPage(sessionId: string, query?: GetRunEventPageQuery) {
    return this.read('get', '/api/sessions/{session_id}/run-event-page', {
      path: { session_id: sessionId },
      query,
    })
  }

  listActivity(sessionId: string, query?: ListActivityQuery) {
    return this.read('get', '/api/sessions/{session_id}/activity', {
      path: { session_id: sessionId },
      query,
    })
  }

  getToolActivity(sessionId: string, runId: string, query: ToolActivityQuery) {
    return this.read('get', '/api/sessions/{session_id}/runs/{run_id}/tools', {
      path: { session_id: sessionId, run_id: runId },
      query,
    })
  }

  getInstructionText(sessionId: string, body: ApiSchemas['InstructionTextRequest']) {
    return this.read('post', '/api/sessions/{session_id}/instruction-text', {
      path: { session_id: sessionId },
      body,
    })
  }

  getMessageCharacters(sessionId: string, query: MessageCharactersQuery) {
    return this.read('get', '/api/sessions/{session_id}/message-characters', {
      path: { session_id: sessionId },
      query,
    })
  }

  getMessageBodies(sessionId: string, query: MessageBodiesQuery) {
    return this.read('get', '/api/sessions/{session_id}/message-bodies', {
      path: { session_id: sessionId },
      query,
    })
  }

  getEvent(sessionId: string, eventId: number) {
    return this.read('get', '/api/sessions/{session_id}/events/{event_id}', {
      path: { session_id: sessionId, event_id: eventId },
    })
  }

  getToolExecution(sessionId: string, executionId: string) {
    return this.read('get', '/api/sessions/{session_id}/tool-executions/{execution_id}', {
      path: { session_id: sessionId, execution_id: executionId },
    })
  }

  getPatch(sessionId: string, eventId: number) {
    return this.read('get', '/api/sessions/{session_id}/patches/{event_id}', {
      path: { session_id: sessionId, event_id: eventId },
    })
  }

  streamEvents(sessionId: string, query: StreamEventsQuery, handlers: SessionEventHandlers) {
    const path = '/api/sessions/{session_id}/events' satisfies PathFor<'get'>
    return openSessionEventStream(
      apiUrl(this.baseUrl, path, { session_id: sessionId }, query),
      handlers,
    )
  }

  sendMessage(sessionId: string, body: ApiSchemas['SendMessageRequest']) {
    return this.read('post', '/api/sessions/{session_id}/messages', {
      path: { session_id: sessionId },
      body,
    })
  }

  async sendFollowUp(sessionId: string, runId: string, body: ApiSchemas['SendFollowUpRequest']) {
    await this.request('post', '/api/sessions/{session_id}/runs/{run_id}/follow-ups', {
      path: { session_id: sessionId, run_id: runId },
      body,
    })
  }

  async stopRun(sessionId: string, runId: string) {
    await this.request('post', '/api/sessions/{session_id}/runs/{run_id}/stop', {
      path: { session_id: sessionId, run_id: runId },
    })
  }

  async cancelQueuedRun(sessionId: string, runId: string) {
    await this.request('post', '/api/sessions/{session_id}/runs/{run_id}/cancel', {
      path: { session_id: sessionId, run_id: runId },
    })
  }

  publicationApprovals(sessionId: string) {
    return this.read('get', '/api/sessions/{session_id}/publication-approvals', {
      path: { session_id: sessionId },
    })
  }

  publicationDiff(sessionId: string, approvalId: string) {
    return this.read('get', '/api/sessions/{session_id}/publication-approvals/{approval_id}/diff', {
      path: { session_id: sessionId, approval_id: approvalId },
    })
  }

  async decidePublication(
    sessionId: string,
    approvalId: string,
    body: ApiSchemas['DecidePublicationRequest'],
  ) {
    await this.request('post', '/api/sessions/{session_id}/publication-approvals/{approval_id}', {
      path: { session_id: sessionId, approval_id: approvalId },
      body,
    })
  }

  async setManagedTarget(sessionId: string, body: ApiSchemas['SetManagedTargetRequest']) {
    await this.request('post', '/api/sessions/{session_id}/managed-targets', {
      path: { session_id: sessionId },
      body,
    })
  }

  async revokePublication(sessionId: string, body: ApiSchemas['PublicationScopeDTO']) {
    await this.request('post', '/api/sessions/{session_id}/publication-approvals/revoke', {
      path: { session_id: sessionId },
      body,
    })
  }
}

export function createHttpXiApi(options?: HttpXiApiOptions): XiApi {
  const http = new HttpXiApi(options)
  return {
    environments: http,
    environmentConfig: http,
    sessions: http,
    history: http,
    runs: http,
    publications: http,
  }
}
