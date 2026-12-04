import { isComposing } from 'coding-agent-ui/text'
import { Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useConversationSearch, type MessageMatch } from '@/application/conversation-search'
import type { HistoryRecord } from '@/domain/history'
import type { Run } from '@/domain/run'
import {
  Button,
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
  SearchInput,
  SearchResultList,
  SearchResultItem,
  Notice,
} from 'coding-agent-ui'
import { historyMessageId } from './history-message-id'

const matchesPerPage = 30

function emptySearchStatus(failed: boolean, historyError: string | undefined, complete: boolean) {
  if (failed) return 'Search unavailable. Reopen to retry.'
  if (historyError) return historyError
  return complete ? 'No matching messages.' : 'Searching…'
}

export function FindMessage({
  sessionId,
  runs,
  events,
  hasUnloadedRuns,
  paged,
  onChoose,
}: {
  sessionId: string
  runs: readonly Run[]
  events: readonly HistoryRecord[]
  hasUnloadedRuns: boolean
  paged: boolean
  onChoose: (match: MessageMatch) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(matchesPerPage)
  const input = useRef<HTMLInputElement>(null)
  const chosen = useRef<string | null>(null)
  const enter = useRef(false)
  const term = query.trim()
  const {
    matches,
    current,
    canChooseFirst,
    needsHistory,
    failed,
    historyError,
    retryHistory,
    reset,
  } = useConversationSearch(sessionId, runs, events, open, term, limit, hasUnloadedRuns, paged)
  useEffect(() => {
    if (enter.current && open && current && (canChooseFirst || !needsHistory)) {
      enter.current = false
      if (matches.length) choose(matches[0])
    }
  }, [open, matches, current, canChooseFirst, needsHistory])
  function choose(match: MessageMatch) {
    chosen.current = historyMessageId(match.target)
    onChoose(match)
    setOpen(false)
  }
  return (
    <Dialog
      open={open}
      onOpenChangeComplete={(visible) => {
        if (!visible && chosen.current)
          document.getElementById(chosen.current)?.focus({ preventScroll: true })
      }}
      onOpenChange={(next) => {
        if (next) {
          chosen.current = null
          enter.current = false
          reset()
          setQuery('')
          setLimit(matchesPerPage)
        }
        setOpen(next)
      }}
    >
      <DialogTrigger
        render={
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            aria-label="Find message"
            title="Find message"
          />
        }
      >
        <Search size={16} />
      </DialogTrigger>
      <DialogContent
        size="wide"
        initialFocus={input}
        finalFocus={() => !chosen.current}
      >
        <DialogTitle>Find message</DialogTitle>
        <SearchInput
          ref={input}
          type="search"
          aria-label="Search this conversation"
          placeholder="Search this conversation"
          value={query}
          onChange={(e) => {
            enter.current = false
            setQuery(e.target.value)
            setLimit(matchesPerPage)
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !isComposing(e.nativeEvent) && term) {
              e.preventDefault()
              if (canChooseFirst) choose(matches[0])
              else enter.current = !current || needsHistory
            }
          }}
        />
        {term && !matches.length && (
          <Notice>{emptySearchStatus(failed, historyError, current && !needsHistory)}</Notice>
        )}
        {term && historyError && (
          <Button type="button" onClick={retryHistory}>
            Retry history
          </Button>
        )}
        <SearchResultList>
          {matches.slice(0, limit).map((m) => (
            <SearchResultItem
              type="button"
              key={historyMessageId(m.target)}
              onClick={() => choose(m)}
            >
              <strong>
                Run {m.runIndex + 1} · {m.speaker}
              </strong>
              <small>{m.excerpt}</small>
            </SearchResultItem>
          ))}
          {matches.length > limit && (
            <SearchResultItem type="button" onClick={() => setLimit(limit + matchesPerPage)}>
              Show more matches
            </SearchResultItem>
          )}
        </SearchResultList>
      </DialogContent>
    </Dialog>
  )
}
