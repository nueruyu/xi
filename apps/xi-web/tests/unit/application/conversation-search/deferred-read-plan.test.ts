import { expect, it } from 'vitest'
import { planDeferredReads } from '@/application/conversation-search/deferred-read-plan'

const candidates = Array.from({ length: 300 }, (_, i) => ({ id: i, runIndex: 300 - i }))
const page = { candidates, matches: [], limit: 30, canFilter: true, ready: true }

it('reads at most one API batch, selecting inventories or bodies by the newest candidate', () => {
  const summaries = planDeferredReads(page)
  expect(summaries.characterIds).toEqual(candidates.slice(0, 256).map(({ id }) => id))
  expect(summaries.bodyIds).toEqual([])
  const bodies = planDeferredReads({ ...page, canFilter: false })
  expect(bodies.bodyIds).toEqual(candidates.slice(0, 32).map(({ id }) => id))
  const known = [{ ...candidates[0], characters: null }, candidates[1]]
  expect(planDeferredReads({ ...page, candidates: known }).bodyIds).toEqual([0])
})

it('waits for the current worker page and reads archives only if they could change the results', () => {
  const matches = [{ runIndex: 302 }, { runIndex: 301 }]
  expect(planDeferredReads({ ...page, limit: 1, matches })).toMatchObject({
    needsHistory: false,
    canChooseFirst: true,
    characterIds: [],
    bodyIds: [],
  })
  expect(planDeferredReads({ ...page, matches, ready: false })).toMatchObject({
    needsHistory: true,
    canChooseFirst: true,
    characterIds: [],
    bodyIds: [],
  })
  expect(planDeferredReads({ ...page, matches: [{ runIndex: 300 }] }).canChooseFirst).toBe(false)
})
