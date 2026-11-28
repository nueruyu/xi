export function literalPattern(query: string) {
  return new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'iu')
}

export function matchingLines(lines: readonly string[], query: string): number[] {
  if (!query) return []
  const pattern = literalPattern(query)
  const matches: number[] = []
  for (const [index, line] of lines.entries()) {
    if (pattern.test(line)) matches.push(index)
  }
  return matches
}
