import type { MessageLocation } from '@/application/history'

export function promptMessageId(runId: string) {
  return 'prompt-' + runId
}

export function eventMessageId(eventId: number) {
  return 'event-' + eventId
}

export function transcriptMessageId(location: MessageLocation) {
  return location.kind === 'prompt'
    ? promptMessageId(location.runId)
    : eventMessageId(location.eventId)
}
