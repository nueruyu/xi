import {
  UnconfirmedDelivery,
  type SessionPolicy,
  type SessionConnection,
  type SessionDetail,
  type SessionGateway,
} from '@/application/session'
import type {
  Activity,
  ApprovalDecision,
  FollowUp,
  MessageRef,
  PublicationApprovals,
  PublicationDiff,
  PublicationProposal,
  PublicationScope,
  Run,
  RunStatus,
} from '@/domain/run'
import type { Session, SessionListItem, SessionWorkState } from '@/domain/session'
import { HttpError, request, requestEmpty } from '@/infrastructure/http'

interface SessionDTO {
  id: string
  environment_id: string
  environment_name: string
  repositories: string[]
  title: string
  created_at: string
  deleting: boolean
}

interface SessionListItemDTO extends SessionDTO {
  work_state: SessionWorkState | null
  queued_runs: number
  last_event_id?: number
}

interface RunDTO {
  id: string
  prompt: string
  prompt_ref?: string
  follow_ups: (FollowUp & { prompt_ref?: string })[]
  status: RunStatus
  created_at: string
}

interface RunEventDTO {
  id: number
  run_id: string
  kind: string
  text: string
  text_deferred?: boolean
  detail_deferred?: boolean
  tool_call_id?: string | null
  observed_at?: string | null
  detail: string | null
  repository: string | null
}

function toSession(dto: SessionDTO): Session {
  return {
    id: dto.id,
    environmentId: dto.environment_id,
    environmentName: dto.environment_name,
    repositories: dto.repositories,
    title: dto.title,
    createdAt: dto.created_at,
    deleting: dto.deleting,
  }
}

function toRun(dto: RunDTO): Run {
  return {
    id: dto.id,
    prompt: dto.prompt,
    promptRef: dto.prompt_ref,
    followUps: dto.follow_ups.map((f) => ({
      id: f.id,
      prompt: f.prompt,
      delivered: f.delivered,
      promptRef: f.prompt_ref,
    })),
    status: dto.status,
    createdAt: dto.created_at,
  }
}

function toActivity(dto: RunEventDTO): Activity {
  return {
    id: dto.id,
    runId: dto.run_id,
    kind: dto.kind,
    text: dto.text,
    textDeferred: dto.text_deferred,
    toolCallId: dto.tool_call_id,
    detailDeferred: dto.detail_deferred,
    observedAt: dto.observed_at,
    detail: dto.detail,
    repository: dto.repository,
  }
}

function sessionPath(id: string) {
  return `/sessions/${encodeURIComponent(id)}`
}

async function confirmDelivery<T>(operation: Promise<T>): Promise<T> {
  try {
    return await operation
  } catch (error) {
    if (
      error instanceof HttpError &&
      error.status < 500 &&
      error.status !== 408 &&
      error.status !== 429
    )
      throw error
    throw new UnconfirmedDelivery()
  }
}

async function readMessageText(id: string, refs: readonly MessageRef[], characters: boolean) {
  const events = refs.filter((ref): ref is number => typeof ref === 'number')
  const instructions = refs.filter((ref): ref is string => typeof ref === 'string')
  const result = new Map<MessageRef, string | null>()
  if (events.length) {
    const params = new URLSearchParams(events.map((eventId) => ['ids', String(eventId)]))
    if (characters) params.set('bucketed', 'true')
    try {
      const data = await request<Record<string, string | null>>(
        `${sessionPath(id)}/${characters ? 'message-characters' : 'message-bodies'}?${params}`,
      )
      for (const [key, value] of Object.entries(data)) result.set(Number(key), value)
    } catch (error) {
      if (
        !characters ||
        !(error instanceof HttpError) ||
        (error.status !== 404 && error.status !== 405)
      )
        throw error
      for (const eventId of events) result.set(eventId, null)
    }
  }
  if (instructions.length) {
    const data = await request<Record<string, string | null>>(
      `${sessionPath(id)}/instruction-text`,
      'POST',
      { ids: instructions, characters_only: characters, bucketed: characters },
    )
    for (const [key, value] of Object.entries(data)) result.set(key, value)
  }
  return result
}

interface ProposalDTO extends Omit<PublicationProposal, 'runId' | 'baseBranch'> {
  can_grant?: boolean
  run_id: string
  base_branch: string | null
}

export class HttpSessionGateway implements SessionGateway {
  getRepositoryPolicy(id: string) {
    return request<SessionPolicy>(sessionPath(id) + '/repository-policy')
  }

  saveRepositoryPolicy(id: string, text: string) {
    return request<SessionPolicy>(sessionPath(id) + '/repository-policy', 'PUT', { session: text })
  }

  async listSessions(): Promise<readonly SessionListItem[]> {
    const data = await request<{ sessions: SessionListItemDTO[] }>('/sessions')
    return data.sessions.map((item) => ({
      ...toSession(item),
      workState: item.work_state ?? null,
      queuedRuns: item.queued_runs ?? 0,
      lastEventId: item.last_event_id,
    }))
  }

  async createSession(environmentId: string, title: string): Promise<Session> {
    const data = await request<{ session: SessionDTO }>('/sessions', 'POST', {
      environment_id: environmentId,
      title,
    })
    return toSession(data.session)
  }

  async renameSession(id: string, title: string): Promise<Session> {
    return toSession(await request<SessionDTO>(sessionPath(id), 'PATCH', { title }))
  }

  async getSession(id: string): Promise<SessionDetail> {
    const data = await request<{ session: SessionDTO; runs: RunDTO[]; events: RunEventDTO[] }>(
      `${sessionPath(id)}?compact=true&defer_patch_inputs=true&message_window=50&defer_old_tools=true&defer_old_instructions=true`,
    )
    return {
      session: toSession(data.session),
      runs: data.runs.map(toRun),
      events: data.events.map(toActivity),
    }
  }

  async getActivityPage(id: string, after: number) {
    try {
      const data = await request<{ events: RunEventDTO[] }>(
        `${sessionPath(id)}/activity?cursor=${after}&defer_patch_inputs=true`,
      )
      return data.events.map(toActivity)
    } catch (error) {
      if (error instanceof HttpError && error.status === 404) return null
      throw error
    }
  }

  async getToolPage(id: string, runId: string, after: number, through: number) {
    const url = `${sessionPath(id)}/runs/${encodeURIComponent(runId)}/tools?cursor=${after}&through=${through}`
    const data = await request<{ events: RunEventDTO[] }>(url)
    return data.events.map(toActivity)
  }

  getMessageCharacters(id: string, ids: readonly MessageRef[]) {
    return readMessageText(id, ids, true)
  }

  getMessageBodies(id: string, ids: readonly MessageRef[]) {
    return readMessageText(id, ids, false)
  }

  async getEvent(id: string, eventId: number) {
    return toActivity(await request<RunEventDTO>(`${sessionPath(id)}/events/${eventId}`))
  }

  getPatch(id: string, eventId: number) {
    return request<string>(`${sessionPath(id)}/patches/${eventId}`)
  }

  async getSessionRuns(id: string, after?: number) {
    const suffix = after === undefined ? '' : '?after=' + after
    const data = await request<{ runs: RunDTO[]; partial?: boolean }>(
      `${sessionPath(id)}/runs${suffix}`,
    )
    return { runs: data.runs.map(toRun), partial: data.partial === true }
  }

  async deleteSession(id: string): Promise<void> {
    await request<void>(sessionPath(id), 'DELETE')
  }

  async sendMessage(id: string, prompt: string, submissionId?: string): Promise<Run> {
    return confirmDelivery(
      request<{ run: RunDTO }>(`${sessionPath(id)}/messages`, 'POST', {
        prompt,
        submission_id: submissionId,
      }).then((data) => {
        if (!data?.run?.id) throw new UnconfirmedDelivery()
        return toRun(data.run)
      }),
    )
  }

  async sendFollowUp(
    id: string,
    runId: string,
    prompt: string,
    submissionId?: string,
  ): Promise<void> {
    await confirmDelivery(
      requestEmpty(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/follow-ups`, 'POST', {
        prompt,
        submission_id: submissionId,
      }),
    )
  }

  async cancelQueuedRun(id: string, runId: string): Promise<void> {
    await request<void>(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/cancel`, 'POST')
  }

  async stopRun(id: string, runId: string): Promise<void> {
    await request<void>(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/stop`, 'POST')
  }

  async getPublicationApprovals(id: string): Promise<PublicationApprovals> {
    const data = await request<{ pending: ProposalDTO[]; grants: PublicationScope[] }>(
      `${sessionPath(id)}/publication-approvals`,
    )
    return {
      grants: data.grants,
      pending: data.pending.map(({ run_id, base_branch, can_grant, ...proposal }) => ({
        ...proposal,
        canGrant: can_grant,
        runId: run_id,
        baseBranch: base_branch,
      })),
    }
  }

  async getPublicationDiff(id: string, approvalId: string): Promise<PublicationDiff> {
    const { base_commit, commit, patch } = await request<{
      base_commit: string
      commit: string
      patch: string
    }>(`${sessionPath(id)}/publication-approvals/${encodeURIComponent(approvalId)}/diff`)
    return { baseCommit: base_commit, commit, patch }
  }

  async decidePublication(
    id: string,
    approvalId: string,
    decision: ApprovalDecision,
  ): Promise<void> {
    await request<void>(
      `${sessionPath(id)}/publication-approvals/${encodeURIComponent(approvalId)}`,
      'POST',
      { decision },
    )
  }

  async revokePublication(id: string, scope: PublicationScope): Promise<void> {
    await request<void>(`${sessionPath(id)}/publication-approvals/revoke`, 'POST', scope)
  }

  subscribe(
    id: string,
    after: number,
    onEvent: (event: Activity) => void,
    onConnection?: (status: SessionConnection) => void,
  ): () => void {
    let source: EventSource
    let retry: number | undefined
    let cursor = after
    function connect() {
      source = new EventSource(
        `/api${sessionPath(id)}/events?cursor=${cursor}&compact=true&defer_patch_inputs=true`,
      )
      source.onopen = () => onConnection?.('live')
      source.onerror = () => {
        onConnection?.('disconnected')
        // Browsers retry dropped streams, but close permanently on some HTTP errors.
        if (source.readyState === EventSource.CLOSED) retry = window.setTimeout(connect, 3000)
      }
      source.addEventListener('activity', (event: MessageEvent<string>) => {
        const entry = toActivity(JSON.parse(event.data) as RunEventDTO)
        cursor = Math.max(cursor, entry.id)
        onEvent(entry)
      })
    }
    connect()
    return () => {
      window.clearTimeout(retry)
      source.close()
    }
  }
}
