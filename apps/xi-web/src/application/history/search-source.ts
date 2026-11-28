import type { InstructionText, Run } from '@/domain/run'
import {
  type MessageRef,
  acceptedFollowUp,
  isAssistantMessage,
  type TranscriptEntry,
} from '@/domain/history'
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
  const messages: SearchMessage[] = []
  const deferred: DeferredMessage[] = []
  function instruction(input: InstructionText, runIndex: number, target: string) {
    if (input.promptRef)
      deferred.push({ id: input.promptRef, runIndex, characters: input.searchCharacters })
    else messages.push({ text: input.prompt, target, runIndex, speaker: 'You' })
  }
  for (let i = runs.length - 1; i >= 0; i--) {
    const run = runs[i]
    instruction(run, i, messageTarget.prompt(run.id))
    for (const entry of byRun.get(run.id) ?? []) {
      const target = messageTarget.event(entry.id)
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
