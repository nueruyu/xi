import { literalPattern } from './literal-pattern.js'
import { highlightRange } from './range-highlight.js'
import { findTextRange } from './text-range.js'

// A match may cross text nodes when the Markdown renderer adds syntax spans.
function matchingRange(body: Element, query: string) {
  return findTextRange(body, literalPattern(query), (node) => {
    const hidden = node.parentElement?.closest('button, [aria-hidden="true"]')
    return !hidden || !body.contains(hidden)
  })
}

/** Reveal a match inside MessageMarkdown, returning a function that clears the highlight. */
export function revealMarkdownMatch(panel: HTMLElement, message: HTMLElement, query: string) {
  const body = message.querySelector('.message-markdown')
  const range = body && matchingRange(body, query)
  if (!range) {
    message.scrollIntoView({ block: 'center' })
    return
  }
  const inner = range.startContainer.parentElement?.closest<HTMLElement>('pre, .markdown-table')
  let clear: (() => void) | undefined
  function reveal(match: Range) {
    if (inner) {
      const bounds = match.getClientRects()[0]
      const box = inner.getBoundingClientRect()
      if (bounds && (bounds.top < box.top || bounds.bottom > box.bottom))
        inner.scrollTop += bounds.top - box.top - (inner.clientHeight - bounds.height) / 2
      if (bounds && (bounds.left < box.left || bounds.right > box.right))
        inner.scrollLeft +=
          bounds.left - box.left - Math.max(0, (inner.clientWidth - bounds.width) / 2)
    }
    const bounds = match.getClientRects()[0]
    if (bounds)
      panel.scrollTop +=
        bounds.top - panel.getBoundingClientRect().top - (panel.clientHeight - bounds.height) / 2
    clear?.()
    clear = highlightRange('coding-agent-markdown-match', match)
  }
  reveal(range)
  // Lazy syntax highlighting replaces the plain code text with token spans.
  const Observer = body.ownerDocument.defaultView?.MutationObserver
  const observer =
    inner &&
    Observer &&
    new Observer(() => {
      const updated = matchingRange(body, query)
      if (updated) reveal(updated)
      observer?.disconnect()
    })
  if (inner && observer) observer.observe(inner, { childList: true, subtree: true })
  return () => {
    observer?.disconnect()
    clear?.()
  }
}
