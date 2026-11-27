import { describe, expect, it } from 'vitest'
import type { Activity } from '@/domain/session'
import { appendActivity, latestDiffs } from '@/application/sessions/_activity'

function activity(id: number, text: string, repository = 'example/xi'): Activity {
  return { id, text, kind: 'diff', runId: 'run', detail: null, repository }
}

describe('session activity', () => {
  it('merges reconnects without duplicating or reordering activity', () => {
    const events = [activity(2, 'second')]
    expect(appendActivity(events, events[0])).toBe(events)
    expect(appendActivity(events, activity(1, 'first')).map((event) => event.id)).toEqual([1, 2])
  })

  it('keeps the latest diff for each repository, including an empty diff', () => {
    const events = [activity(1, '+ old'), activity(2, '+ tools', 'example/tools'), activity(3, '')]
    expect(latestDiffs(events).get('example/xi')?.text).toBe('')
    expect(latestDiffs(events).get('example/tools')?.text).toBe('+ tools')
  })
})
