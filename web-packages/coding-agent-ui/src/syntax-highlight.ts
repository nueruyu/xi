import { common, createLowlight } from 'lowlight'

const highlighter = createLowlight(common)
const extensions: Record<string, string> = {
  tsx: 'typescript',
  jsx: 'javascript',
  mjs: 'javascript',
  cjs: 'javascript',
  mts: 'typescript',
  cts: 'typescript',
  h: 'c',
  hpp: 'cpp',
  jsonc: 'json',
  toml: 'ini',
  sh: 'bash',
  zsh: 'bash',
  cs: 'csharp',
  rs: 'rust',
  vue: 'xml',
  svelte: 'xml',
}

export interface SyntaxToken {
  text: string
  classes: string
}

export function highlightLines(language: string, source: string): SyntaxToken[][] | undefined {
  const name = Object.hasOwn(extensions, language) ? extensions[language] : language
  if (
    !highlighter.registered(name) ||
    source.length > 64_000 ||
    source.split('\n').some((line) => line.length > 4096)
  )
    return
  const tree = highlighter.highlight(name, source)
  const lines: SyntaxToken[][] = [[]]
  function visit(nodes: typeof tree.children, classes: string) {
    for (const node of nodes) {
      if (node.type === 'element') {
        const own = Array.isArray(node.properties.className)
          ? node.properties.className.join(' ')
          : ''
        visit(node.children, (classes + ' ' + own).trim())
      } else if (node.type === 'text') {
        node.value.split('\n').forEach((part, i) => {
          if (i) lines.push([])
          if (part) lines[lines.length - 1].push({ text: part, classes })
        })
      }
    }
  }
  visit(tree.children, '')
  return lines
}

export function highlightDiff(path: string, lines: readonly string[], insideHunk: boolean) {
  const language = path.split('/').at(-1)?.split('.').at(-1)?.toLowerCase() ?? ''
  const colored = new Map<number, SyntaxToken[]>()
  let start = insideHunk ? 0 : lines.findIndex((line) => line.startsWith('@@'))
  while (start >= 0 && start < lines.length) {
    let end = start + 1
    while (end < lines.length && !lines[end].startsWith('@@')) end++
    // A removed multiline literal can have different lexical state from its replacement.
    for (const sign of ['-', '+']) {
      const indices: number[] = []
      for (let i = lines[start].startsWith('@@') ? start + 1 : start; i < end; i++) {
        if (lines[i][0] === sign || lines[i][0] === ' ') indices.push(i)
      }
      const tokens = highlightLines(language, indices.map((i) => lines[i].slice(1)).join('\n'))
      if (tokens) indices.forEach((index, i) => colored.set(index, tokens[i]))
    }
    start = end
  }
  return colored
}
