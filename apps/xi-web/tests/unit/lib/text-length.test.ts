import { expect, test } from 'vitest'
import { exceedsCodePoints } from '@/lib/text-length'

test('counts supplementary characters as code points instead of UTF-16 units', () => {
  const letter = '\u{20bb7}'
  expect(exceedsCodePoints(letter.repeat(10), 10)).toBe(false)
  expect(exceedsCodePoints(letter.repeat(9) + 'ab', 10)).toBe(true)
  expect(exceedsCodePoints('a'.repeat(21), 10)).toBe(true)
})
