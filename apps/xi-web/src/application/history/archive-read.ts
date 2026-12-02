import { characterSummaryBatchSize, messageBodyBatchSize } from '@/application/read-models'
import type { Match } from './conversation-search'
import type { DeferredMessage } from './search-source'

interface ArchiveSearchPage {
  candidates: readonly DeferredMessage[]
  matches: readonly Pick<Match, 'runIndex'>[]
  limit: number
  canScreen: boolean
  ready: boolean
}

export function archiveRead({ candidates, matches, limit, canScreen, ready }: ArchiveSearchPage) {
  const newest = candidates[0]
  const needsHistory =
    newest !== undefined && (matches.length <= limit || matches[limit].runIndex <= newest.runIndex)
  const canChooseFirst = matches.length > 0 && (!newest || matches[0].runIndex > newest.runIndex)
  // The worker returns one extra match. Read archives only after it has filled the requested page.
  const searching = ready && needsHistory
  const screen = canScreen && newest?.characters === undefined
  return {
    needsHistory,
    canChooseFirst,
    characterIds:
      searching && screen
        ? candidates
            .filter((entry) => entry.characters === undefined)
            .slice(0, characterSummaryBatchSize)
            .map((entry) => entry.id)
        : [],
    bodyIds:
      searching && !screen
        ? candidates
            .filter((entry) => !canScreen || entry.characters !== undefined)
            .slice(0, messageBodyBatchSize)
            .map((entry) => entry.id)
        : [],
  }
}
