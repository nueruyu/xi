import { expect, it } from 'vitest'
import { archiveSearchFilter } from '@/application/conversation-search/search-characters'

it('checks only indexable characters against a literal inventory', () => {
  const filter = archiveSearchFilter('A\u3042!')
  expect(filter.mayMatch('za\u3042')).toBe(true)
  expect(filter.mayMatch('a')).toBe(false)
  expect(archiveSearchFilter('!').canScreen).toBe(false)
})

it('reads the server mask with the Unicode code point modulo 960', () => {
  // U+3042 maps to bit 834 in the API mask.
  const filter = archiveSearchFilter('\u3042')
  const mask = '~4' + '0'.repeat(208)
  expect(filter.mayMatch(mask)).toBe(true)
  expect(filter.mayMatch('~2' + '0'.repeat(208))).toBe(false)
  expect(filter.mayMatch('~0')).toBe(false)
})

it('keeps candidates when a summary is unavailable or unrecognized', () => {
  const filter = archiveSearchFilter('a')
  for (const summary of [null, undefined, '~', '~invalid', '~' + '0'.repeat(241)])
    expect(filter.mayMatch(summary)).toBe(true)
  expect(filter.mayMatch('')).toBe(false)
})
