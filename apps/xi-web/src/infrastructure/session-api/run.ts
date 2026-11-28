import type { Run } from '@/domain/run'
import { UnconfirmedDelivery } from '@/application/run'
import { toRun, type RunDTO, toSessionUsage, type SessionUsageDTO } from './models'
import type { RunGateway } from '@/application/ports'
import { request, HttpError, requestEmpty } from '@/infrastructure/http'
import { sessionPath } from './path'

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

export class HttpRunGateway implements RunGateway {
  async getSessionRuns(id: string, after?: number) {
    const suffix = after === undefined ? '' : '?after=' + after
    const data = await request<{
      runs: RunDTO[]
      partial?: boolean
      session_usage?: SessionUsageDTO
    }>(`${sessionPath(id)}/runs${suffix}`)
    return {
      runs: data.runs.map(toRun),
      partial: data.partial === true,
      sessionUsage: toSessionUsage(data.session_usage),
    }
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

  async stopRun(id: string, runId: string): Promise<void> {
    await request<void>(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/stop`, 'POST')
  }

  async cancelQueuedRun(id: string, runId: string): Promise<void> {
    await request<void>(`${sessionPath(id)}/runs/${encodeURIComponent(runId)}/cancel`, 'POST')
  }
}
