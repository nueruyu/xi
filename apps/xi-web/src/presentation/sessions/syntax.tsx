import { highlightLines, highlightDiff, type SyntaxToken } from '@/lib/syntax-highlight'
import { findTextRange } from '@/lib/text-range'
import { literalPattern } from '@/lib/literal-pattern'
import { Fragment, useLayoutEffect, useMemo, useRef } from 'react'

function renderTokens(tokens: readonly SyntaxToken[]) {
  return tokens.map(({ text, classes }, index) =>
    classes ? (
      <span key={index} className={classes}>
        {text}
      </span>
    ) : (
      text
    ),
  )
}

export function CodeTokens({ source, language }: { source: string; language: string }) {
  const lines = useMemo(
    () => highlightLines(language, source)?.map(renderTokens),
    [language, source],
  )
  return lines
    ? lines.map((line, i) => (
        <Fragment key={i}>
          {i > 0 && '\n'}
          {line}
        </Fragment>
      ))
    : source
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
  const colors = useMemo(() => {
    const tokens = highlightDiff(path, lines, insideHunk)
    return new Map([...tokens].map(([index, value]) => [index, renderTokens(value)]))
  }, [path, lines, insideHunk])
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
