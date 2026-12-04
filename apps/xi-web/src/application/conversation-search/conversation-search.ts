import { createMarkdownMatcher } from '@/lib/markdown-search'

export type MessageLocation =
  { kind: 'prompt'; runId: string } | { kind: 'event'; runId: string; eventId: number }

export interface SearchMessage {
  target: MessageLocation
  runIndex: number
  speaker: string
  text: string
}

export interface Match extends Omit<SearchMessage, 'text'> {
  query: string
  excerpt: string
}

export function searchMessages(
  messages: SearchMessage[],
  query: string,
  limit: number,
  cache: Map<string, string>,
): Match[] {
  const found: Match[] = []
  const match = createMarkdownMatcher(query, cache)
  for (const message of messages) {
    const excerpt = match(message.text)
    if (excerpt === undefined) continue
    found.push({
      target: message.target,
      runIndex: message.runIndex,
      speaker: message.speaker,
      query,
      excerpt,
    })
    if (found.length > limit) break
  }
  return found
}
