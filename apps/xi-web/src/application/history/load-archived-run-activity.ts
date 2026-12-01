import type { ArchivedRunActivity, RunHistoryPage } from '@/application/ports'
import type { Activity } from '@/domain/history'

export async function loadArchivedRunActivity(
  runIds: readonly string[],
  readPage: (runIds: readonly string[], after: number) => Promise<RunHistoryPage>,
): Promise<ArchivedRunActivity> {
  const events: Activity[] = []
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
