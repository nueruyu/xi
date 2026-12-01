import type { Activity, ToolHistorySummary } from '@/domain/history'

export async function loadToolHistory(
  summary: ToolHistorySummary,
  readPage: (after: number) => Promise<readonly Activity[]>,
) {
  const events: Activity[] = []
  let cursor = 0
  while (cursor < summary.throughEventId) {
    const page = await readPage(cursor)
    const next = page.at(-1)?.id ?? cursor
    if (next <= cursor || next > summary.throughEventId)
      throw new Error('Incomplete tool activity.')
    events.push(...page)
    cursor = next
  }
  if (events.length !== summary.eventCount)
    throw new Error('Tool activity changed. Refresh the session.')
  return events
}
