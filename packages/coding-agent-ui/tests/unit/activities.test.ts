import { expect, it } from 'vitest'
import { elapsedLabel } from '../../src/agent/activities/activities.js'

it('formats elapsed time without showing negative or invalid durations', () => {
  const start = '2026-01-01T00:00:00Z'
  const time = Date.parse(start)
  expect(elapsedLabel(start, time - 1000)).toBe('0s')
  expect(elapsedLabel(start, time + 59000)).toBe('59s')
  expect(elapsedLabel(start, time + 65000)).toBe('1m 5s')
  expect(elapsedLabel('invalid', time)).toBeNull()
})
