import { characterSummaryBatchSize, messageBodyBatchSize } from '@/application/read-models'
import type { MessageMatch } from './conversation-search'
import type { DeferredMessage } from './search-source'

interface DeferredReadState {
  candidates: readonly DeferredMessage[]
  matches: readonly Pick<MessageMatch, 'runIndex'>[]
  limit: number
  canFilter: boolean
  ready: boolean
}

export function planDeferredReads({
  candidates,
  matches,
  limit,
  canFilter,
  ready,
}: DeferredReadState) {
  const newest = candidates[0]
  const needsHistory =
    newest !== undefined && (matches.length <= limit || matches[limit].runIndex <= newest.runIndex)
  const canChooseFirst = matches.length > 0 && (!newest || matches[0].runIndex > newest.runIndex)
  // The search returns one extra match. Read deferred messages only after it has filled the page.
  const searching = ready && needsHistory
  const readCharacters = canFilter && newest?.characters === undefined
  return {
    needsHistory,
    canChooseFirst,
    characterIds:
      searching && readCharacters
        ? candidates
            .filter((entry) => entry.characters === undefined)
            .slice(0, characterSummaryBatchSize)
            .map((entry) => entry.id)
        : [],
    bodyIds:
      searching && !readCharacters
        ? candidates
            .filter((entry) => !canFilter || entry.characters !== undefined)
            .slice(0, messageBodyBatchSize)
            .map((entry) => entry.id)
        : [],
  }
}
