import type { MessageRef, Run } from '@/domain/run'
import { acceptedFollowUp, isAssistantMessage, type TranscriptEntry } from '@/domain/history'
import type { SearchMessage } from './conversation-search'

export const messageTarget = {
  prompt: (runId: string) => 'prompt-' + runId,
  event: (eventId: number) => 'event-' + eventId,
}

export interface DeferredMessage {
  id: MessageRef
  runIndex: number
  characters?: string | null
}

export function searchSource(
  runs: readonly Run[],
  byRun: ReadonlyMap<string, readonly TranscriptEntry[]>,
) {
  const items: SearchMessage[] = []
  const deferred: DeferredMessage[] = []
  for (let i = runs.length - 1; i >= 0; i--) {
    const run = runs[i]
    if (run.promptRef)
      deferred.push({ id: run.promptRef, runIndex: i, characters: run.searchCharacters })
    else
      items.push({
        text: run.prompt,
        target: messageTarget.prompt(run.id),
        runIndex: i,
        speaker: 'You',
      })
    for (const entry of byRun.get(run.id) ?? []) {
      if (isAssistantMessage(entry)) {
        if (entry.textDeferred) {
          deferred.push({ id: entry.id, runIndex: i, characters: entry.searchCharacters })
          continue
        }
        items.push({
          text: entry.text,
          target: messageTarget.event(entry.id),
          runIndex: i,
          speaker: 'xi',
        })
      } else {
        const follow = acceptedFollowUp(run, entry)
        if (follow?.promptRef)
          deferred.push({
            id: follow.promptRef,
            runIndex: i,
            characters: follow.searchCharacters,
          })
        else if (follow)
          items.push({
            text: follow.prompt,
            target: messageTarget.event(entry.id),
            runIndex: i,
            speaker: 'You',
          })
      }
    }
  }
  return { messages: items, deferred }
}
