import { expect, test } from 'vitest'
import { matchingLines } from '../../src/ui/text/literal-pattern.js'

test('finds literal matches case-insensitively without treating punctuation as syntax', () => {
  expect(matchingLines(['A.b', 'axb', 'changed a.b again', 'A B'], 'a.b')).toEqual([0, 2])
  expect(matchingLines(['anything'], '')).toEqual([])
})
