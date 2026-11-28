import { expect, it } from 'vitest'
import { sessionWorkState } from '@/domain/session'
import { run } from '../../../session-fixtures'

it('gives a stop request precedence over approval and a running job precedence over the queue', () => {
  const queue = { current: run('r', 'running'), queuedCount: 2 }
  expect(sessionWorkState(queue, true, true)).toBe('stopping')
  expect(sessionWorkState({ ...queue, current: run('r', 'stopping') }, true)).toBe('stopping')
  expect(sessionWorkState(queue, true)).toBe('approval')
  expect(sessionWorkState(queue, false)).toBe('running')
  expect(sessionWorkState({ queuedCount: 2 }, true)).toBe('queued')
  expect(sessionWorkState({ queuedCount: 0 }, false)).toBeNull()
})
