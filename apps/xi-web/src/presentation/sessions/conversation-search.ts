import type { Nodes } from 'mdast'
import remarkGfm from 'remark-gfm'
import remarkParse from 'remark-parse'
import { unified } from 'unified'
import { messagePattern } from './message-match'

const parser = unified().use(remarkParse).use(remarkGfm)

export interface SearchMessage {
  target: string
  runIndex: number
  speaker: string
  text: string
}

export interface Match extends Omit<SearchMessage, 'text'> {
  query: string
  excerpt: string
}

function visibleText(node: Nodes): string {
  if (node.type === 'definition' || node.type === 'footnoteDefinition') return ''
  if ('value' in node) return node.value
  if ('alt' in node) return node.alt || 'Image'
  if (!('children' in node)) return '\n'
  const block = ['root', 'blockquote', 'list', 'listItem', 'table', 'tableRow'].includes(node.type)
  return node.children.map(visibleText).join(block ? '\n' : '')
}

// Index only messages that need a rendered-text fallback. Raw source remains searchable.
export function searchMessages(messages: SearchMessage[], query: string, limit: number, cache: Map<string, string>): Match[] {
  const found: Match[] = []
  const pattern = messagePattern(query)
  for (const message of messages) {
    let text = message.text
    let hit = pattern.exec(text)
    if (!hit && /[*_`~[\\&<!]/.test(text)) {
      let rendered = cache.get(text)
      if (rendered === undefined) {
        rendered = visibleText(parser.parse(text))
        cache.set(text, rendered)
      }
      text = rendered
      hit = pattern.exec(text)
    }
    if (!hit) continue
    const start = Math.max(0, hit.index - 30)
    const excerpt = (start ? '…' : '') + text.slice(start, hit.index + Math.max(75, query.length))
    found.push({ target: message.target, runIndex: message.runIndex, speaker: message.speaker, query, excerpt })
    if (found.length > limit) break
  }
  return found
}
