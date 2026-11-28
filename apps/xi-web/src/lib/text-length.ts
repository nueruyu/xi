export function exceedsCodePoints(text: string, limit: number): boolean {
  if (text.length <= limit) return false
  if (text.length > limit * 2) return true
  let count = 0
  for (const _ of text) {
    if (++count > limit) return true
  }
  return false
}

// HTML pattern matches Unicode code points, including supplementary characters.
export function codePointLimitPattern(limit: number) {
  return `[\\s\\S]{0,${limit}}`
}
