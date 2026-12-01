import { expect, it, vi } from 'vitest'
import { loadArchivedRunActivity } from '@/application/history/load-archived-run-activity'
import { activity } from '../../../session-fixtures'

it('uses the explicit continuation even when a page is short', async () => {
  const first = activity(4, 'text')
  const second = activity(8, 'completed')
  const read = vi
    .fn()
    .mockResolvedValueOnce({ events: [first], nextCursor: first.id })
    .mockResolvedValueOnce({ events: [second], nextCursor: null })
  await expect(loadArchivedRunActivity(['r'], read)).resolves.toEqual({
    runIds: ['r'],
    events: [first, second],
  })
  expect(read.mock.calls).toEqual([
    [['r'], 0],
    [['r'], 4],
  ])
})

it('does not mark a requested run as covered if its continuation is invalid', async () => {
  const read = vi.fn().mockResolvedValue({ events: [activity(4, 'text')], nextCursor: 3 })
  await expect(loadArchivedRunActivity(['r'], read)).rejects.toThrow(
    'Invalid run history continuation',
  )
})
