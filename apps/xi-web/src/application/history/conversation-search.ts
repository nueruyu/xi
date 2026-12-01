import { literalPattern } from 'coding-agent-ui/text'
import { markdownText } from 'coding-agent-ui/markdown-text'

const markdownSyntax = /[*_`~[\\&<!]/
const entityImageOrNonAscii = /[&!]|[^\x00-\x7f]/
const excerptBeforeMatch = 30
const excerptFromMatch = 75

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

function renderedSearchText(text: string, required: readonly string[], cache: Map<string, string>) {
  const cached = cache.get(text)
  if (cached !== undefined) return cached
  // Plain ASCII markup cannot introduce missing letters or digits. Entities,
  // image fallback labels, and Unicode case folding need the full parser.
  if (required.length && !entityImageOrNonAscii.test(text)) {
    const lower = text.toLowerCase()
    if (!required.every((character) => lower.includes(character))) return undefined
  }
  const rendered = markdownText(text)
  cache.set(text, rendered)
  return rendered
}

// Index only messages that need a rendered-text fallback. Raw source remains searchable.
export function searchMessages(
  messages: SearchMessage[],
  query: string,
  limit: number,
  cache: Map<string, string>,
): Match[] {
  const found: Match[] = []
  const pattern = literalPattern(query)
  const required = [...new Set(query.toLowerCase().match(/[a-z0-9]/g))]
  for (const message of messages) {
    let text = message.text
    let hit = pattern.exec(text)
    if (!hit && markdownSyntax.test(text)) {
      const rendered = renderedSearchText(text, required, cache)
      if (rendered === undefined) continue
      text = rendered
      hit = pattern.exec(text)
    }
    if (!hit) continue
    const start = Math.max(0, hit.index - excerptBeforeMatch)
    const excerpt =
      (start ? '…' : '') + text.slice(start, hit.index + Math.max(excerptFromMatch, query.length))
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
