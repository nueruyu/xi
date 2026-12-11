import type { SearchableMessages } from '@/application/read-models'
import {
  mergeRunHistoryRecords,
  restoreDeferredMessages,
  retainInstructionText,
} from '@/application/session-cache'
import type { InstructionText, Run } from '@/domain/run'
import {
  type MessageRef,
  buildRunHistories,
  type HistoryRecord,
  acceptedFollowUp,
  isAssistantMessage,
  type RunHistory,
} from '@/domain/history'
import type { MessageLocation, SearchableMessage } from './conversation-search'

export interface DeferredMessage {
  id: MessageRef
  runIndex: number
  characters?: string | null
}

function collectSearchMessages(runs: readonly Run[], byRun: ReadonlyMap<string, RunHistory>) {
  const messages: SearchableMessage[] = []
  const deferred: DeferredMessage[] = []
  function instruction(input: InstructionText, runIndex: number, target: MessageLocation) {
    if (input.promptRef)
      deferred.push({ id: input.promptRef, runIndex, characters: input.searchCharacters })
    else messages.push({ text: input.prompt, target, runIndex, speaker: 'You' })
  }
  for (let i = runs.length - 1; i >= 0; i--) {
    const run = runs[i]
    instruction(run, i, { kind: 'prompt', runId: run.id })
    for (const entry of byRun.get(run.id) ?? []) {
      const target: MessageLocation = { kind: 'event', runId: run.id, eventId: entry.id }
      if (!isAssistantMessage(entry)) {
        const follow = acceptedFollowUp(run, entry)
        if (follow) instruction(follow, i, target)
        continue
      }
      if (entry.textDeferred)
        deferred.push({ id: entry.id, runIndex: i, characters: entry.searchCharacters })
      else messages.push({ text: entry.text, target, runIndex: i, speaker: 'xi' })
    }
  }
  return { messages, deferred }
}

export function buildSearchSource(
  runs: readonly Run[],
  events: readonly HistoryRecord[],
  searchableMessages?: SearchableMessages,
) {
  if (!searchableMessages) return collectSearchMessages(runs, buildRunHistories(events))

  // Use the current runs and history, filling in text and older events from the searchable messages.
  const currentRuns = new Map(runs.map((run) => [run.id, run]))
  const mergedRuns = retainInstructionText(
    searchableMessages.runs
      .map((run) => {
        const current = currentRuns.get(run.id)
        currentRuns.delete(run.id)
        return current ?? run
      })
      .concat([...currentRuns.values()]),
    searchableMessages.runs,
  )
  const currentWithText = restoreDeferredMessages(events, searchableMessages.events)
  const mergedEvents = mergeRunHistoryRecords(currentWithText, searchableMessages.events)
  return collectSearchMessages(mergedRuns, buildRunHistories(mergedEvents))
}
