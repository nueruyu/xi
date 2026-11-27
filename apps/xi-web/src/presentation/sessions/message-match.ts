// The match may cross text nodes after Markdown or syntax highlighting has rendered.
export function messagePattern(query: string) {
  return new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'iu')
}

export function matchingRange(root: Element, query: string): Range | undefined {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: node => {
      const hidden = node.parentElement?.closest('button, [aria-hidden="true"]')
      return hidden && root.contains(hidden) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
    },
  })
  const nodes: Text[] = []
  const parts: string[] = []
  for (let node = walker.nextNode(); node instanceof Text; node = walker.nextNode()) {
    nodes.push(node)
    parts.push(node.data)
  }
  const match = messagePattern(query).exec(parts.join(''))
  if (!match) return
  const end = match.index + match[0].length
  let offset = 0
  const range = document.createRange()
  for (const node of nodes) {
    const next = offset + node.length
    if (offset <= match.index && match.index < next) range.setStart(node, match.index - offset)
    if (offset < end && end <= next) {
      range.setEnd(node, end - offset)
      return range
    }
    offset = next
  }
}

export function revealMessageMatch(panel: HTMLElement, message: HTMLElement, query: string) {
  const body = message.querySelector('.message-markdown')
  const range = body && matchingRange(body, query)
  if (!range) {
    message.scrollIntoView({ block: 'center' })
    return
  }
  const inner = range.startContainer.parentElement?.closest<HTMLElement>('pre, .markdown-table')
  function reveal(match: Range) {
    if (inner) {
      const bounds = match.getClientRects()[0]
      const box = inner.getBoundingClientRect()
      if (bounds && (bounds.top < box.top || bounds.bottom > box.bottom))
        inner.scrollTop += bounds.top - box.top - (inner.clientHeight - bounds.height) / 2
      if (bounds && (bounds.left < box.left || bounds.right > box.right))
        inner.scrollLeft += bounds.left - box.left - Math.max(0, (inner.clientWidth - bounds.width) / 2)
    }
    const bounds = match.getClientRects()[0]
    if (bounds) panel.scrollTop += bounds.top - panel.getBoundingClientRect().top - (panel.clientHeight - bounds.height) / 2
    if (typeof Highlight !== 'undefined' && CSS.highlights) CSS.highlights.set('message-match', new Highlight(match))
  }
  reveal(range)
  // Lazy syntax highlighting replaces the plain code text with token spans.
  const observer = inner && new MutationObserver(() => {
    const updated = matchingRange(body, query)
    if (updated) reveal(updated)
    observer?.disconnect()
  })
  if (inner && observer) observer.observe(inner, { childList: true, subtree: true })
  return () => {
    observer?.disconnect()
    CSS.highlights?.delete('message-match')
  }
}
