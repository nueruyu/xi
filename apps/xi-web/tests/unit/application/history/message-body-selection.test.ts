import { expect, it } from 'vitest'
import { selectMessageBodyIds } from '@/application/history/message-body-selection'

it('prioritizes an explicitly requested message over the nearby batch', () => {
  const nearby = Array.from({ length: 40 }, (_, i) => i + 1)
  const ids = selectMessageBodyIds(true, [...nearby, 'requested'], new Set(nearby), 'requested')
  expect(ids).toEqual(['requested', ...nearby.slice(0, 31)])
  expect(selectMessageBodyIds(false, nearby, new Set(nearby), 1)).toEqual([])
})
