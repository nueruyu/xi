import { literalPattern } from 'coding-agent-ui/text'
import { markdownText } from 'coding-agent-ui/markdown-text'

const markdownSyntax = /[*_`~[\\&<!]/
const entityImageOrNonAscii = /[&!]|[^\x00-\x7f]/
const excerptBeforeMatch = 30
const excerptFromMatch = 75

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

// Search the source first and parse rendered Markdown only when needed.
export function createMarkdownMatcher(query: string, cache: Map<string, string>) {
  const pattern = literalPattern(query)
  const required = [...new Set(query.toLowerCase().match(/[a-z0-9]/g))]
  return (source: string): string | undefined => {
    let text = source
    let hit = pattern.exec(text)
    if (!hit && markdownSyntax.test(text)) {
      const rendered = renderedSearchText(text, required, cache)
      if (rendered === undefined) return
      text = rendered
      hit = pattern.exec(text)
    }
    if (!hit) return
    const start = Math.max(0, hit.index - excerptBeforeMatch)
    return (
      (start ? '…' : '') + text.slice(start, hit.index + Math.max(excerptFromMatch, query.length))
    )
  }
}
