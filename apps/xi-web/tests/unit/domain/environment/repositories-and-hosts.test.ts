import { expect, it } from 'vitest'
import { normalizeHttpsHosts, repositorySlug } from '@/domain/environment'

it.each<[string, string | null]>([
  [' Owner/Repo ', 'owner/repo'],
  ['HTTPS://GITHUB.COM//Owner/Repo.git/', 'owner/repo'],
  ['https://example.com/Owner/Repo', null],
  ['owner/nested/repo', null],
  ['owner/-repo', null],
  ['owner/..', null],
  ['owner/.git.git', null],
  ['owner/a.b-c_d', 'owner/a.b-c_d'],
])('parses the repository slug for %s', (input, expected) => {
  expect(repositorySlug(input)).toBe(expected)
})

it('normalizes exact hosts and counts unique entries against the allowance', () => {
  const hosts = Array.from({ length: 64 }, (_, i) => `host${i}.example`)
  expect(normalizeHttpsHosts([...hosts, ' HOST0.Example '])).toEqual(hosts)
  expect(() => normalizeHttpsHosts([...hosts, 'extra.example'])).toThrow()
})

it('accepts a 63-character DNS label and rejects an oversized label or a non-host', () => {
  const label = 'a'.repeat(63)
  expect(normalizeHttpsHosts([label + '.example'])).toEqual([label + '.example'])
  for (const value of [label + 'a.example', '*.example', '127.0.0.1', 'https://host.example'])
    expect(() => normalizeHttpsHosts([value]), value).toThrow()
})
