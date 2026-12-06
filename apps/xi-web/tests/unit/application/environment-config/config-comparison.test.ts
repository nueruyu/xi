import { createMockXiApi } from '@xi/api-client/mock'
import { expect, it } from 'vitest'
import { sameConfig } from '@/application/environment-config'

const api = createMockXiApi({ getItem: () => null, setItem: () => {} }).environmentConfig

async function preview(text: string) {
  return (await api.previewEnvironmentConfig({ text, repositories: ['owner/repo'] })).resolution
}

it('ignores TOML comments, empty tables and implicit network defaults', async () => {
  const before = await preview('')
  const after = await preview(
    '# comment\n[network.allowed_https_hosts]\ninherit = true\nadd = []\nremove = []\n[repositories."owner/repo"]',
  )
  expect(sameConfig(before, after, 'environment')).toBe(true)
})

it('compares actual values without depending on host order', async () => {
  const before = await preview(
    '[network.allowed_https_hosts]\nadd = ["a.example.org", "b.example.org"]',
  )
  const after = await preview(
    '[network.allowed_https_hosts]\nadd = ["b.example.org", "a.example.org"]',
  )
  expect(sameConfig(before, after, 'environment')).toBe(true)
  expect(sameConfig(before, await preview(''), 'environment')).toBe(false)
})

it('distinguishes explicit permissions from inherited permissions', async () => {
  const before = await preview('')
  const after = await preview('[repositories."owner/repo"]\nread = "allow"')
  expect(sameConfig(before, after, 'environment')).toBe(false)
  const explicit = await preview('[repositories."owner/repo"]\ncreate_pull_request = "ask"')
  expect(sameConfig(before, explicit, 'environment')).toBe(false)
})
