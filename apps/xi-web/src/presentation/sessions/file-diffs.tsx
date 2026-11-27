import { ChevronRight, FileCode2 } from 'lucide-react'
import { lazy, Suspense, useMemo, useRef, useState } from 'react'
import { CopyButton } from '@/presentation/ui/copy-button'
import { Button } from '@/presentation/ui/button'

const DiffTokens = lazy(() => import('./syntax').then(({ DiffTokens }) => ({ default: DiffTokens })))

function gitPath(value: string) {
  let path = value.split('\t')[0]
  if (path.startsWith('"') && path.endsWith('"')) {
    const escaped: Record<string, string> = { t: '\t', n: '\n', r: '\r', b: '\b', f: '\f', v: '\v', a: '\x07' }
    path = path.slice(1, -1).replace(/(?:\\[0-7]{3})+|\\(.)/g, (chunk: string, char?: string) => {
      if (char !== undefined) return escaped[char] ?? char
      const bytes = chunk.split('\\').slice(1).map((octal) => parseInt(octal, 8))
      return new TextDecoder().decode(Uint8Array.from(bytes))
    })
  }
  return path
}

function parseFiles(patch: string) {
  const files = patch.trimEnd() ? patch.split(/^(?=diff --git )/m) : []
  return files.map((block) => {
    const lines = block.split('\n')
    if (lines.at(-1) === '') lines.pop()
    const hunk = lines.findIndex((line) => line.startsWith('@@'))
    const headers = hunk < 0 ? lines : lines.slice(0, hunk)
    const headerPath = (prefix: string) => {
      const raw = headers.find((line) => line.startsWith(prefix))?.slice(prefix.length)
      return raw && raw !== '/dev/null' ? gitPath(raw).replace(/^[ab]\//, '') : undefined
    }
    const rename = headers.find((line) => line.startsWith('rename to ') || line.startsWith('copy to '))
    const names = lines[0].match(/^diff --git (?:"(?:\\.|[^"\\])*"|a\/.*?) ("(?:\\.|[^"\\])*"|b\/.*)$/)
    const path = headerPath('+++ ') ?? headerPath('--- ') ?? (rename && gitPath(rename.slice(rename.indexOf(' to ') + 4)))
      ?? (names && gitPath(names[1]).replace(/^b\//, '')) ?? 'Patch'
    let added = 0, removed = 0
    if (hunk >= 0) for (let i = hunk + 1; i < lines.length; i++) {
      if (lines[i].startsWith('+')) added++
      else if (lines[i].startsWith('-')) removed++
    }
    return { path, lines, hunk, added, removed, patch: block }
  })
}

function FileDiff({ file, initialOpen }: { file: ReturnType<typeof parseFiles>[number]; initialOpen: boolean }) {
  const [open, setOpen] = useState(initialOpen)
  const [limit, setLimit] = useState(200)
  const pathPress = useRef<{ x: number; y: number } | null>(null)
  const visible = useMemo(() => file.lines.slice(0, limit), [file.lines, limit])
  return <div className="file-diff-card copy-group"><details className="file-diff" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary onPointerDown={(event) => {
      pathPress.current = event.target instanceof Element && event.target.closest('code')
        ? { x: event.clientX, y: event.clientY } : null
    }} onClick={(event) => {
      const start = pathPress.current
      if (!start || event.detail === 0 || Math.hypot(start.x - event.clientX, start.y - event.clientY) < 2) return
      const selection = window.getSelection()
      if (selection?.type === 'Range' && event.currentTarget.contains(selection.anchorNode)) {
        event.preventDefault()
      }
    }}><ChevronRight size={14} /><FileCode2 size={15} /><code>{file.path}</code>
      <span className="diff-count"><b>+{file.added}</b> <i>−{file.removed}</i></span>
    </summary>
    {open && <><pre tabIndex={0} aria-label={'Diff for ' + file.path}><code><Suspense fallback={visible.join('\n')}>
      <DiffTokens path={file.path} lines={visible} hunk={file.hunk} />
    </Suspense></code></pre>
    {limit < file.lines.length && <Button type="button" size="sm" variant="outline" onClick={() => setLimit(limit + 200)}>Show more lines</Button>}</>}
  </details><CopyButton label={'Copy patch for ' + file.path} text={file.patch} /></div>
}

export function FileDiffs({ patch }: { patch: string }) {
  const files = useMemo(() => parseFiles(patch), [patch])
  return <div className="file-diffs">{files.map((file, index) =>
    <FileDiff key={file.path + ':' + index} file={file} initialOpen={files.length === 1} />)}</div>
}
