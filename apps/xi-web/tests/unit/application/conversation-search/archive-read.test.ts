import { expect, it } from 'vitest'
import { archiveRead } from '@/application/conversation-search/archive-read'

const candidates = Array.from({ length: 300 }, (_, i) => ({ id: i, runIndex: 300 - i }))
const page = { candidates, matches: [], limit: 30, canScreen: true, ready: true }

it('reads at most one API batch, selecting inventories or bodies by the newest candidate', () => {
  const summaries = archiveRead(page)
  expect(summaries.characterIds).toEqual(candidates.slice(0, 256).map(({ id }) => id))
  expect(summaries.bodyIds).toEqual([])
  const bodies = archiveRead({ ...page, canScreen: false })
  expect(bodies.bodyIds).toEqual(candidates.slice(0, 32).map(({ id }) => id))
  const known = [{ ...candidates[0], characters: null }, candidates[1]]
  expect(archiveRead({ ...page, candidates: known }).bodyIds).toEqual([0])
})

it('waits for the current worker page and reads archives only if they could change the results', () => {
  const matches = [{ runIndex: 302 }, { runIndex: 301 }]
  expect(archiveRead({ ...page, limit: 1, matches })).toMatchObject({
    needsHistory: false,
    canChooseFirst: true,
    characterIds: [],
    bodyIds: [],
  })
  expect(archiveRead({ ...page, matches, ready: false })).toMatchObject({
    needsHistory: true,
    canChooseFirst: true,
    characterIds: [],
    bodyIds: [],
  })
  expect(archiveRead({ ...page, matches: [{ runIndex: 300 }] }).canChooseFirst).toBe(false)
})
