export function findTextRange(
  root: Element,
  pattern: RegExp,
  include: (node: Node) => boolean = () => true,
): Range | undefined {
  const walker = root.ownerDocument.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => (include(node) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
  })
  const nodes: Text[] = []
  const parts: string[] = []
  for (let child = walker.nextNode(); child; child = walker.nextNode()) {
    const node = child as Text // The tree walker includes only text nodes.
    nodes.push(node)
    parts.push(node.data)
  }
  const match = pattern.exec(parts.join(''))
  if (!match || !match[0].length) return
  const end = match.index + match[0].length
  let offset = 0
  const range = root.ownerDocument.createRange()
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
