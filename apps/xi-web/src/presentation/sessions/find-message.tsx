import { Search } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import type { TranscriptEntry } from '@/application/session'
import type { Run } from '@/domain/run'
import { Button } from '@/presentation/ui/button'
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from '@/presentation/ui/dialog'

import { messagePattern } from './message-match'

interface Match {
  target: string
  runIndex: number
  speaker: string
  excerpt: string
  query: string
}

export function FindMessage({ runs, byRun, onChoose }: {
  runs: readonly Run[]
  byRun: ReadonlyMap<string, readonly TranscriptEntry[]>
  onChoose: (match: Match) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(30)
  const input = useRef<HTMLInputElement>(null)
  const chosen = useRef<string | null>(null)
  const matches = useMemo(() => {
    const term = query.trim()
    const found: Match[] = []
    if (!open || !term) return found
    const pattern = messagePattern(term)
    function match(text: string, target: string, runIndex: number, speaker: string) {
      const occurrence = pattern.exec(text)
      if (!occurrence) return
      const at = occurrence.index
      const start = Math.max(0, at - 30)
      found.push({ target, runIndex, speaker, query: term, excerpt: (start ? '…' : '') + text.slice(start, at + Math.max(75, term.length)) })
    }
    for (let i = runs.length - 1; i >= 0 && found.length <= limit; i--) {
      const run = runs[i]
      match(run.prompt, 'prompt-' + run.id, i, 'You')
      for (const entry of byRun.get(run.id) ?? []) {
        if (found.length > limit) break
        if (entry.kind === 'text' || entry.kind === 'completed') match(entry.text, 'event-' + entry.id, i, 'xi')
        if (entry.kind === 'follow_up_accepted') {
          const follow = run.followUps.find(f => f.id === entry.detail)
          if (follow) match(follow.prompt, 'event-' + entry.id, i, 'You')
        }
      }
    }
    return found
  }, [open, query, limit, runs, byRun])
  function choose(match: Match) {
    chosen.current = match.target
    onChoose(match)
    setOpen(false)
  }
  return <Dialog open={open} onOpenChange={next => {
    if (next) { chosen.current = null; setQuery(''); setLimit(30) }
    setOpen(next)
  }}>
    <DialogTrigger render={<Button type="button" size="icon-sm" variant="ghost" aria-label="Find message" title="Find message" />}>
      <Search size={16} />
    </DialogTrigger>
    <DialogContent className="workbench-dialog find-session" initialFocus={input}
      finalFocus={() => chosen.current ? document.getElementById(chosen.current) : true}>
      <DialogTitle>Find message</DialogTitle>
      <input ref={input} type="search" aria-label="Search this conversation" placeholder="Search this conversation"
        value={query} onChange={e => { setQuery(e.target.value); setLimit(30) }}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing && e.nativeEvent.keyCode !== 229 && matches.length) {
            e.preventDefault()
            choose(matches[0])
          }
        }} />
      {query.trim() && !matches.length && <p role="status">No matching messages.</p>}
      <div className="session-matches">
        {matches.slice(0, limit).map(m => <button type="button" key={m.target} onClick={() => choose(m)}>
          <strong>Run {m.runIndex + 1} · {m.speaker}</strong><small>{m.excerpt}</small>
        </button>)}
        {matches.length > limit && <button type="button" onClick={() => setLimit(limit + 30)}>Show more matches</button>}
      </div>
    </DialogContent>
  </Dialog>
}
