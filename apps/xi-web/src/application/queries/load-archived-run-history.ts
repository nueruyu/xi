import type { ArchivedRunHistory, RunHistoryPage } from '@/application/read-models'
import type { HistoryRecord } from '@/domain/history'

export async function loadArchivedRunHistory(
  runIds: readonly string[],
  readPage: (runIds: readonly string[], after: number) => Promise<RunHistoryPage>,
): Promise<ArchivedRunHistory> {
  const events: HistoryRecord[] = []
  let after = 0
  for (;;) {
    const page = await readPage(runIds, after)
    events.push(...page.events)
    if (page.nextCursor === null) return { runIds, events }
    if (!(page.nextCursor > after) || page.nextCursor !== page.events.at(-1)?.id)
      throw new Error('Invalid run history continuation.')
    after = page.nextCursor
  }
}
