import type { SessionDetail, SessionGateway } from '@/application/sessions'
import type { Activity, Publication, Run, RunStatus, Session } from '@/domain/session'
import { request } from '@/infrastructure/http'

interface SessionDTO {
  id: string
  environment_id: string
  environment_name: string
  repositories: string[]
  title: string
  created_at: string
  deleting: boolean
}

interface RunDTO {
  id: string
  prompt: string
  publication: Publication
  status: RunStatus
  created_at: string
}

interface RunEventDTO {
  id: number
  run_id: string
  kind: string
  text: string
  detail: string | null
  repository: string | null
}

function toSession(dto: SessionDTO): Session {
  return {
    id: dto.id, environmentId: dto.environment_id, environmentName: dto.environment_name,
    repositories: dto.repositories, title: dto.title, createdAt: dto.created_at, deleting: dto.deleting,
  }
}

function toRun(dto: RunDTO): Run {
  return { id: dto.id, prompt: dto.prompt, publication: dto.publication, status: dto.status, createdAt: dto.created_at }
}

function toActivity(dto: RunEventDTO): Activity {
  return { id: dto.id, runId: dto.run_id, kind: dto.kind, text: dto.text, detail: dto.detail, repository: dto.repository }
}

function sessionPath(id: string) {
  return `/sessions/${encodeURIComponent(id)}`
}

export class HttpSessionGateway implements SessionGateway {
  async listSessions(): Promise<readonly Session[]> {
    const data = await request<{ sessions: SessionDTO[] }>('/sessions')
    return data.sessions.map(toSession)
  }

  async createSession(environmentId: string, title: string): Promise<Session> {
    const data = await request<{ session: SessionDTO }>('/sessions', 'POST', { environment_id: environmentId, title })
    return toSession(data.session)
  }

  async getSession(id: string): Promise<SessionDetail> {
    const data = await request<{ session: SessionDTO; runs: RunDTO[]; events: RunEventDTO[] }>(sessionPath(id))
    return { session: toSession(data.session), runs: data.runs.map(toRun), events: data.events.map(toActivity) }
  }

  async deleteSession(id: string): Promise<void> {
    await request<void>(sessionPath(id), 'DELETE')
  }

  async sendMessage(id: string, prompt: string, publication?: Publication): Promise<Run> {
    const data = await request<{ run: RunDTO }>(`${sessionPath(id)}/messages`, 'POST', { prompt, publication })
    return toRun(data.run)
  }

  async sendFollowUp(id: string, runId: string, prompt: string): Promise<void> {
    await request<void>(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/follow-ups`, 'POST', { prompt })
  }

  async stopRun(id: string, runId: string): Promise<void> {
    await request<void>(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/stop`, 'POST')
  }

  subscribe(id: string, after: number, onEvent: (event: Activity) => void): () => void {
    const source = new EventSource(`/api${sessionPath(id)}/events?cursor=${after}`)
    source.addEventListener('activity', (event: MessageEvent<string>) => {
      onEvent(toActivity(JSON.parse(event.data) as RunEventDTO))
    })
    return () => source.close()
  }
}
