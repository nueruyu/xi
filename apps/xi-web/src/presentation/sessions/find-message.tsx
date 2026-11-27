import { Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useMessageBodies, useMessageCharacters, type TranscriptEntry } from '@/application/session'
import type { MessageRef, Run } from '@/domain/run'
import { Button } from '@/presentation/ui/button'
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from '@/presentation/ui/dialog'

import type { Match, SearchMessage } from './conversation-search'

export function FindMessage({ sessionId, runs, byRun, onChoose }: {
  sessionId: string
  runs: readonly Run[]
  byRun: ReadonlyMap<string, readonly TranscriptEntry[]>
  onChoose: (match: Match) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(30)
  const input = useRef<HTMLInputElement>(null)
  const chosen = useRef<string | null>(null)
  const worker = useRef<Worker | null>(null)
  const sequence = useRef(0)
  const enter = useRef(false)
  const [result, setResult] = useState<{ source: SearchMessage[]; query: string; matches: Match[] } | null>(null)
  const [failed, setFailed] = useState(false)
  const term = query.trim()
  const { messages, deferred } = useMemo(() => {
    const items: SearchMessage[] = []
    const deferred: { id: MessageRef; runIndex: number; characters?: string | null }[] = []
    if (!open) return { messages: items, deferred }
    for (let i = runs.length - 1; i >= 0; i--) {
      const run = runs[i]
      if (run.promptRef) deferred.push({ id: run.promptRef, runIndex: i, characters: run.searchCharacters })
      else items.push({ text: run.prompt, target: 'prompt-' + run.id, runIndex: i, speaker: 'You' })
      for (const entry of byRun.get(run.id) ?? []) {
        if (entry.kind === 'text' || entry.kind === 'completed') {
          if (entry.textDeferred) {
            deferred.push({ id: entry.id, runIndex: i, characters: entry.searchCharacters })
            continue
          }
          items.push({ text: entry.text, target: 'event-' + entry.id, runIndex: i, speaker: 'xi' })
        } else if (entry.kind === 'follow_up_accepted') {
          const follow = run.followUps.find(f => f.id === entry.detail)
          if (follow?.promptRef) deferred.push({ id: follow.promptRef, runIndex: i, characters: follow.searchCharacters })
          else if (follow) items.push({ text: follow.prompt, target: 'event-' + entry.id, runIndex: i, speaker: 'You' })
        }
      }
    }
    return { messages: items, deferred }
  }, [open, runs, byRun])
  const current = result?.query === term && result.source === messages
  const matches = current ? result.matches : []
  // These characters have stable case-insensitive equivalents in the API inventory.
  // Other characters are still matched against the original Markdown by the worker.
  const required = useMemo(() => [...new Set(term.toLowerCase().match(/[a-z0-9\u3041-\u3096\u30a1-\u30fa\u3400-\u4dbf\u4e00-\u9fff]/g))], [term])
  const candidates = useMemo(() => {
    // A marked summary encodes code-point buckets. The worker verifies every retained candidate.
    const mask = required.reduce((bits, c) => bits | (1n << BigInt(c.codePointAt(0)! % 960)), 0n)
    return deferred.filter(({ characters }) => {
      if (characters == null || !required.length) return true
      if (!characters.startsWith('~')) return required.every(char => characters.includes(char))
      if (!/^~[0-9a-f]{1,240}$/.test(characters)) return true
      return (BigInt('0x' + characters.slice(1)) & mask) === mask
    })
  }, [deferred, required])
  const newestDeferredRun = candidates[0]?.runIndex ?? -1
  const needsHistory = newestDeferredRun >= 0 && (matches.length <= limit || matches[limit].runIndex <= newestDeferredRun)
  const canChooseFirst = matches.length > 0 && matches[0].runIndex > newestDeferredRun
  const searching = open && term && current && needsHistory
  const screen = required.length > 0 && candidates[0]?.characters === undefined
  const characters = useMessageCharacters(sessionId, searching && screen
    ? candidates.filter(entry => entry.characters === undefined).slice(0, 256).map(entry => entry.id) : [])
  const bodies = useMessageBodies(sessionId, searching && !screen
    ? candidates.filter(entry => !required.length || entry.characters !== undefined).slice(0, 32).map(entry => entry.id) : [])
  const historyError = characters.error?.message ?? bodies.error?.message
  const retryHistory = () => void (characters.error ? characters.refetch() : bodies.refetch())
  useEffect(() => {
    if (!open) return
    const instance = new Worker(new URL('./conversation-search.worker.ts', import.meta.url), { type: 'module' })
    worker.current = instance
    instance.onerror = () => setFailed(true)
    return () => { instance.terminate(); worker.current = null }
  }, [open])
  useEffect(() => { worker.current?.postMessage(messages) }, [messages])
  useEffect(() => {
    const instance = worker.current
    if (!instance || !term) return
    const request = ++sequence.current
    instance.onmessage = ({ data }: MessageEvent<{ request: number; matches: Match[] }>) => {
      if (data.request === request) setResult({ source: messages, query: term, matches: data.matches })
    }
    instance.postMessage({ request, query: term, limit })
    return () => { instance.onmessage = null }
  }, [open, messages, term, limit])
  useEffect(() => {
    if (enter.current && open && current && (canChooseFirst || !needsHistory)) {
      enter.current = false
      if (matches.length) choose(matches[0])
    }
  }, [open, result, current, canChooseFirst, needsHistory])
  function choose(match: Match) {
    chosen.current = match.target
    onChoose(match)
    setOpen(false)
  }
  return <Dialog open={open} onOpenChangeComplete={visible => {
    if (!visible && chosen.current) document.getElementById(chosen.current)?.focus({ preventScroll: true })
  }} onOpenChange={next => {
    if (next) { chosen.current = null; enter.current = false; setResult(null); setFailed(false); setQuery(''); setLimit(30) }
    setOpen(next)
  }}>
    <DialogTrigger render={<Button type="button" size="icon-sm" variant="ghost" aria-label="Find message" title="Find message" />}>
      <Search size={16} />
    </DialogTrigger>
    <DialogContent className="workbench-dialog find-session" initialFocus={input}
      finalFocus={() => !chosen.current}>
      <DialogTitle>Find message</DialogTitle>
      <input ref={input} type="search" aria-label="Search this conversation" placeholder="Search this conversation"
        value={query} onChange={e => { enter.current = false; setQuery(e.target.value); setLimit(30) }}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing && e.nativeEvent.keyCode !== 229 && term) {
            e.preventDefault()
            if (canChooseFirst) choose(matches[0])
            else enter.current = !current || needsHistory
          }
        }} />
      {term && !matches.length && <p role="status">{failed ? 'Search unavailable. Reopen to retry.' : historyError ? historyError : current && !needsHistory ? 'No matching messages.' : 'Searching…'}</p>}
      {term && historyError && <Button type="button" onClick={retryHistory}>Retry history</Button>}
      <div className="session-matches">
        {matches.slice(0, limit).map(m => <button type="button" key={m.target} onClick={() => choose(m)}>
          <strong>Run {m.runIndex + 1} · {m.speaker}</strong><small>{m.excerpt}</small>
        </button>)}
        {matches.length > limit && <button type="button" onClick={() => setLimit(limit + 30)}>Show more matches</button>}
      </div>
    </DialogContent>
  </Dialog>
}
