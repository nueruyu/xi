import type { Nodes } from 'mdast'
import remarkGfm from 'remark-gfm'
import remarkParse from 'remark-parse'
import { unified } from 'unified'

const parser = unified().use(remarkParse).use(remarkGfm)

function visibleText(node: Nodes): string {
  if (node.type === 'definition' || node.type === 'footnoteDefinition') return ''
  if ('value' in node) return node.value
  if ('alt' in node) return node.alt || 'Image'
  if (!('children' in node)) return '\n'
  const block = ['root', 'blockquote', 'list', 'listItem', 'table', 'tableRow'].includes(node.type)
  return node.children.map(visibleText).join(block ? '\n' : '')
}

export function markdownText(source: string): string {
  return visibleText(parser.parse(source))
}
