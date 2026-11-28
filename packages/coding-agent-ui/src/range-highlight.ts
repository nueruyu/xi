export function highlightRange(name: string, range: Range) {
  const view = range.startContainer.ownerDocument?.defaultView
  const registry = view?.CSS?.highlights
  if (!registry || typeof view?.Highlight !== 'function') return
  const highlight = registry.get(name) ?? new view.Highlight()
  highlight.add(range)
  registry.set(name, highlight)
  return () => {
    highlight.delete(range)
    if (highlight.size === 0 && registry.get(name) === highlight) registry.delete(name)
  }
}
