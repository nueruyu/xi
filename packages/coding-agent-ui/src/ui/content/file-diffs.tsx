import { Input } from '../controls/index.js'
import { isComposing } from '../text/index.js'
import { ChevronDown, ChevronRight, ChevronUp, FileCode2 } from 'lucide-react'
import { lazy, Suspense, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Button } from '../controls/index.js'
import { CopyButton } from '../controls/index.js'

import { matchingLines } from '../text/index.js'
import { parseGitPatch, patchLineKind } from './git-patch.js'

const pageSize = 200
const DiffTokens = lazy(() =>
  import('./syntax.js').then(({ DiffTokens }) => ({ default: DiffTokens })),
)

function FileDiff({
  file,
  initialOpen,
}: {
  file: ReturnType<typeof parseGitPatch>[number]
  initialOpen: boolean
}) {
  const [open, setOpen] = useState(initialOpen)
  const [limit, setLimit] = useState(pageSize)
  const pathPress = useRef<{ x: number; y: number } | null>(null)
  const pane = useRef<HTMLPreElement>(null)
  const readingPosition = useRef<{ top: number; left: number } | null>(null)
  const [query, setQuery] = useState('')
  const [matchIndex, setMatchIndex] = useState(0)
  const term = query.trim()
  const matches = useMemo(() => matchingLines(file.lines, term), [file.lines, term])
  const index = Math.min(matchIndex, matches.length - 1)
  const line = matches[index] ?? -1
  const start =
    line < 0 ? 0 : Math.max(0, Math.min(line - pageSize / 2, file.lines.length - pageSize))
  const end = line < 0 ? limit : start + pageSize
  const visible = useMemo(() => file.lines.slice(start, end), [file.lines, start, end])
  const visibleHunk = file.hunk < 0 ? -1 : Math.max(0, file.hunk - start)
  useLayoutEffect(() => {
    const saved = readingPosition.current
    if (!term && saved && pane.current) {
      pane.current.scrollTo({ top: saved.top, left: saved.left })
      readingPosition.current = null
    }
  }, [term])
  function changeQuery(value: string) {
    if (!term && value.trim() && pane.current) {
      readingPosition.current = { top: pane.current.scrollTop, left: pane.current.scrollLeft }
    }
    setMatchIndex(0)
    setQuery(value)
  }
  function step(direction: number) {
    if (matches.length) setMatchIndex((index + direction + matches.length) % matches.length)
  }
  return (
    <div className="file-diff-card copy-group">
      <details
        className="file-diff"
        open={open}
        onToggle={(event) => setOpen(event.currentTarget.open)}
      >
        <summary
          onPointerDown={(event) => {
            pathPress.current =
              event.target instanceof Element && event.target.closest('code')
                ? { x: event.clientX, y: event.clientY }
                : null
          }}
          onClick={(event) => {
            const start = pathPress.current
            if (
              !start ||
              event.detail === 0 ||
              Math.hypot(start.x - event.clientX, start.y - event.clientY) < 2
            )
              return
            const selection = window.getSelection()
            if (selection?.type === 'Range' && event.currentTarget.contains(selection.anchorNode)) {
              event.preventDefault()
            }
          }}
        >
          <ChevronRight size={14} />
          <FileCode2 size={15} />
          <code>{file.path}</code>
          <span className="diff-count">
            <b>+{file.added}</b> <i>−{file.removed}</i>
          </span>
        </summary>
        {open && (
          <>
            {file.lines.length > pageSize && (
              <div className="diff-search">
                <Input
                  type="search"
                  aria-label={'Find a line in ' + file.path}
                  placeholder="Find a line in this patch"
                  value={query}
                  onChange={(event) => changeQuery(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !isComposing(event.nativeEvent)) {
                      event.preventDefault()
                      step(event.shiftKey ? -1 : 1)
                    }
                  }}
                />
                {term && (
                  <>
                    <small role="status">
                      {matches.length
                        ? index + 1 + ' of ' + matches.length + ' · patch line ' + (line + 1)
                        : 'No matching lines'}
                    </small>
                    <Button
                      type="button"
                      size="icon-sm"
                      variant="ghost"
                      aria-label="Previous matching line"
                      disabled={matches.length < 2}
                      onClick={() => step(-1)}
                    >
                      <ChevronUp />
                    </Button>
                    <Button
                      type="button"
                      size="icon-sm"
                      variant="ghost"
                      aria-label="Next matching line"
                      disabled={matches.length < 2}
                      onClick={() => step(1)}
                    >
                      <ChevronDown />
                    </Button>
                  </>
                )}
              </div>
            )}
            <pre ref={pane} tabIndex={0} aria-label={'Diff for ' + file.path}>
              <code>
                <Suspense
                  fallback={visible.map((text, index) => (
                    <span
                      key={index}
                      className={'diff-line ' + patchLineKind(text, index, visibleHunk)}
                    >
                      {text}
                      {'\n'}
                    </span>
                  ))}
                >
                  <DiffTokens
                    path={file.path}
                    lines={visible}
                    hunk={visibleHunk}
                    insideHunk={file.hunk >= 0 && start > file.hunk}
                    selected={line < 0 ? -1 : line - start}
                    query={term}
                  />
                </Suspense>
              </code>
            </pre>
            {!term && limit < file.lines.length && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setLimit(limit + pageSize)}
              >
                Show more lines
              </Button>
            )}
          </>
        )}
      </details>
      <CopyButton label={'Copy patch for ' + file.path} text={file.patch} />
    </div>
  )
}

export function FileDiffs({ patch, label }: { patch: string; label?: string }) {
  const files = useMemo(() => parseGitPatch(patch), [patch])
  return (
    <div className="file-diffs" aria-label={label}>
      {files.map((file, index) => (
        <FileDiff key={file.path + ':' + index} file={file} initialOpen={files.length === 1} />
      ))}
    </div>
  )
}
