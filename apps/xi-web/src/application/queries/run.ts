import { HttpError, type RunApi } from '@xi/api-client'
import { mutationOptions, queryOptions } from '@tanstack/react-query'
import { toRun, toSessionUsage } from '@/application/api-mapping'
import type { CachedSession } from '@/application/session-cache'
import { UnconfirmedDelivery } from './delivery-error'
import { queryKeys } from './keys'

async function sendInstruction(
  api: RunApi,
  id: string,
  runId: string | null,
  prompt: string,
  submissionId?: string,
) {
  const body = { prompt, submission_id: submissionId }
  try {
    if (runId !== null) {
      await api.sendFollowUp(id, runId, body)
      return
    }
    const data = await api.sendMessage(id, body)
    if (!data?.run?.id) throw new UnconfirmedDelivery()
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

export const runQueries = {
  list: (
    api: Pick<RunApi, 'listSessionRuns'>,
    id: string,
    cached: () => CachedSession | undefined,
  ) =>
    queryOptions({
      queryKey: queryKeys.runs(id),
      queryFn: async () => {
        // Events seen before this request are already committed on the server.
        const snapshot = cached()
        const page = await api.listSessionRuns(id, { after: snapshot?.runUpdateCursor })
        return {
          cursor: snapshot?.liveResumeCursor ?? 0,
          runs: page.runs.map(toRun),
          partial: page.partial === true,
          sessionUsage: toSessionUsage(page.session_usage),
        }
      },
    }),
  sendInstruction: (api: RunApi, id: string) =>
    mutationOptions({
      mutationFn: ({
        draft,
        runId,
      }: {
        draft: { text: string; submissionId: string }
        runId: string | null
      }) => sendInstruction(api, id, runId, draft.text, draft.submissionId),
    }),
  stop: (api: RunApi, id: string) =>
    mutationOptions({ mutationFn: (runId: string) => api.stopRun(id, runId) }),
  cancel: (api: RunApi, id: string) =>
    mutationOptions({ mutationFn: (runId: string) => api.cancelQueuedRun(id, runId) }),
}
