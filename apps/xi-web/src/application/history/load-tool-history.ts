import type { Activity } from '@/domain/history'

export async function loadToolHistory(
  marker: Activity,
  readPage: (after: number) => Promise<readonly Activity[]>,
) {
  const events: Activity[] = []
  let cursor = 0
  while (cursor < marker.id) {
    const page = await readPage(cursor)
    const next = page.at(-1)?.id ?? cursor
    if (next <= cursor || next > marker.id) throw new Error('Incomplete tool activity.')
    events.push(...page)
    cursor = next
  }
  if (events.length !== Number(marker.text))
    throw new Error('Tool activity changed. Refresh the session.')
  return events
}
