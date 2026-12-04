import type { MessageLocation } from '@/application/conversation-search'

export function promptMessageId(runId: string) {
  return 'prompt-' + runId
}

export function eventMessageId(eventId: number) {
  return 'event-' + eventId
}

export function historyMessageId(location: MessageLocation) {
  return location.kind === 'prompt'
    ? promptMessageId(location.runId)
    : eventMessageId(location.eventId)
}
