import type { Activity } from '@/domain/history'

const activityPageSize = 100

export async function loadRunActivity(
  read: (after: number) => Promise<readonly Activity[] | null>,
): Promise<readonly Activity[]> {
  const events: Activity[] = []
  let after = 0
  for (;;) {
    const page = await read(after)
    if (!page) throw new Error('Earlier history is unavailable.')
    const last = page.at(-1)?.id
    if (last !== undefined && last <= after) throw new Error('Invalid history cursor.')
    events.push(...page)
    if (page.length < activityPageSize || last === undefined) return events
    after = last
  }
}
