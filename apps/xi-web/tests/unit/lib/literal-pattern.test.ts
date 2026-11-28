import { expect, test } from 'vitest'
import { matchingLines } from '@/lib/literal-pattern'

test('finds literal matches case-insensitively without treating punctuation as syntax', () => {
  expect(matchingLines(['A.b', 'axb', 'changed a.b again', 'A B'], 'a.b')).toEqual([0, 2])
  expect(matchingLines(['anything'], '')).toEqual([])
})
