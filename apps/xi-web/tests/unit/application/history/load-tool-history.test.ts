import { expect, it, vi } from 'vitest'
import { loadToolHistory } from '@/application/history/load-tool-history'
import { activity } from '../../../session-fixtures'

const call = activity(2, 'tool_call')
const result = activity(5, 'tool_result')
const marker = { ...activity(5, 'tool_history'), text: '2' }

it('reads to the marker, allowing gaps occupied by other events', async () => {
  const read = vi.fn().mockResolvedValueOnce([call]).mockResolvedValueOnce([result])
  await expect(loadToolHistory(marker, read)).resolves.toEqual([call, result])
  expect(read.mock.calls).toEqual([[0], [2]])
})

it.each([
  ['empty page', []],
  ['repeated cursor', [call]],
  ['past the marker', [activity(6, 'tool_result')]],
])('rejects an incomplete transcript with a %s', async (_, page) => {
  const read = vi.fn().mockResolvedValueOnce([call]).mockResolvedValueOnce(page)
  await expect(loadToolHistory(marker, read)).rejects.toThrow('Incomplete tool activity')
  expect(read).toHaveBeenCalledTimes(2)
})

it('rejects an incorrect event count even if the cursor reaches the marker', async () => {
  await expect(loadToolHistory(marker, async () => [result])).rejects.toThrow(
    'Tool activity changed',
  )
})
