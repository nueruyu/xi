import { findTextRange } from '@/lib/text-range'
import { literalPattern } from '@/lib/literal-pattern'
import { common, createLowlight } from 'lowlight'
import { Fragment, useLayoutEffect, useMemo, useRef, type ReactNode } from 'react'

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

function highlightLines(language: string, source: string): ReactNode[][] | undefined {
  const name = Object.hasOwn(extensions, language) ? extensions[language] : language
  if (
    !highlighter.registered(name) ||
    source.length > 64_000 ||
    source.split('\n').some((line) => line.length > 4096)
  )
    return
  const tree = highlighter.highlight(name, source)
  const lines: ReactNode[][] = [[]]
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
          const line = lines[lines.length - 1]
          if (part)
            line.push(
              classes ? (
                <span key={line.length} className={classes}>
                  {part}
                </span>
              ) : (
                part
              ),
            )
        })
      }
    }
  }
  visit(tree.children, '')
  return lines
}

export function CodeTokens({ source, language }: { source: string; language: string }) {
  const lines = useMemo(() => highlightLines(language, source), [language, source])
  return lines
    ? lines.map((line, i) => (
        <Fragment key={i}>
          {i > 0 && '\n'}
          {line}
        </Fragment>
      ))
    : source
}

function colorDiff(path: string, lines: readonly string[], insideHunk: boolean) {
  const language = path.split('/').at(-1)?.split('.').at(-1)?.toLowerCase() ?? ''
  const colored = new Map<number, ReactNode[]>()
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

export function DiffTokens({
  path,
  lines,
  hunk,
  insideHunk,
  selected,
  query,
}: {
  path: string
  lines: readonly string[]
  hunk: number
  insideHunk: boolean
  selected: number
  query: string
}) {
  const colors = useMemo(() => colorDiff(path, lines, insideHunk), [path, lines, insideHunk])
  const active = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    const line = active.current
    const pane = line?.closest('pre')
    if (!line || !pane || !query) return
    const range = findTextRange(line, literalPattern(query))
    const bounds = range?.getBoundingClientRect() ?? line.getBoundingClientRect()
    const box = pane.getBoundingClientRect()
    pane.scrollTop += bounds.top - box.top - (pane.clientHeight - bounds.height) / 2
    if (range && (bounds.left < box.left || bounds.right > box.right)) {
      pane.scrollLeft += bounds.left - box.left - Math.max(0, (pane.clientWidth - bounds.width) / 2)
    }
    if (range && typeof Highlight !== 'undefined' && CSS.highlights) {
      const highlights = CSS.highlights.get('diff-match') ?? new Highlight()
      highlights.add(range)
      CSS.highlights.set('diff-match', highlights)
      return () => {
        highlights.delete(range)
        if (!highlights.size) CSS.highlights.delete('diff-match')
      }
    }
  }, [selected, query, lines])
  return lines.map((line, index) => {
    const kind = line.startsWith('@@')
      ? 'hunk'
      : hunk < 0 || index < hunk
        ? 'meta'
        : line.startsWith('+')
          ? 'add'
          : line.startsWith('-')
            ? 'remove'
            : 'context'
    const colored = colors.get(index)
    return (
      <span
        className={'diff-line ' + kind}
        key={index}
        ref={index === selected ? active : undefined}
        data-selected={index === selected || undefined}
      >
        {colored ? (
          <>
            {line[0]}
            {colored}
          </>
        ) : (
          line
        )}
        {'\n'}
      </span>
    )
  })
}
