// Tool output and patches can contain Markdown fences of their own.
export function markdownCodeBlock(text: string) {
  let length = 3
  for (const match of text.matchAll(/`+/g)) length = Math.max(length, match[0].length + 1)
  const fence = '`'.repeat(length)
  return `${fence}\n${text}\n${fence}`
}
