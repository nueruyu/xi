import type { Run, SessionUsage } from '@/domain/run'

export interface RunGateway {
  getSessionRuns(
    id: string,
    after?: number,
  ): Promise<{ runs: readonly Run[]; partial: boolean; sessionUsage?: SessionUsage }>
  sendMessage(id: string, prompt: string, submissionId?: string): Promise<Run>
  sendFollowUp(id: string, runId: string, prompt: string, submissionId?: string): Promise<void>
  stopRun(id: string, runId: string): Promise<void>
  cancelQueuedRun(id: string, runId: string): Promise<void>
}
