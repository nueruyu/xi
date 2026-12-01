import { HttpError, type XiApiClient } from '@xi/api-client'
import type { Run } from '@/domain/run'
import { UnconfirmedDelivery } from '@/application/run'
import type { RunGateway } from '@/application/ports'
import { toRun, toSessionUsage } from './models'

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
  constructor(private readonly api: XiApiClient) {}

  async getSessionRuns(id: string, after?: number) {
    const data = await this.api.listSessionRuns(id, { after })
    return {
      runs: data.runs.map(toRun),
      partial: data.partial === true,
      sessionUsage: toSessionUsage(data.session_usage),
    }
  }

  sendMessage(id: string, prompt: string, submissionId?: string): Promise<Run> {
    return confirmDelivery(
      this.api.sendMessage(id, { prompt, submission_id: submissionId }).then((data) => {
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
    await confirmDelivery(this.api.sendFollowUp(id, runId, { prompt, submission_id: submissionId }))
  }

  stopRun(id: string, runId: string): Promise<void> {
    return this.api.stopRun(id, runId)
  }

  cancelQueuedRun(id: string, runId: string): Promise<void> {
    return this.api.cancelQueuedRun(id, runId)
  }
}
