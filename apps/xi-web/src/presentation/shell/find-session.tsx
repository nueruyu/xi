import { isComposing } from 'coding-agent-ui/text'
import { Search } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { matchingSessions } from '@/domain/session'
import type { useSessions } from '@/application/queries'
import {
  Button,
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
  SearchInput,
  SearchResultList,
  SearchResultItem,
  Notice,
} from 'coding-agent-ui'

export function FindSession({
  sessions,
  onChoose,
}: {
  sessions: ReturnType<typeof useSessions>
  onChoose: (id: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [highlighted, setHighlighted] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const resultList = useRef<HTMLDivElement>(null)
  const listId = useId()
  const results = useMemo(
    () => matchingSessions(sessions.data ?? [], query),
    [query, sessions.data],
  )
  const index = Math.max(
    0,
    results.findIndex((session) => session.id === highlighted),
  )

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (
        event.defaultPrevented ||
        isComposing(event) ||
        event.altKey ||
        event.shiftKey ||
        !(event.ctrlKey || event.metaKey) ||
        event.key.toLowerCase() !== 'k'
      )
        return
      if (
        event.target instanceof Element &&
        event.target.closest(
          'input, textarea, [contenteditable=true], [role=dialog], [role=alertdialog], [role=menu]',
        )
      )
        return
      event.preventDefault()
      setOpen(true)
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])

  useEffect(() => {
    if (open) resultList.current?.children[index]?.scrollIntoView({ block: 'nearest' })
  }, [open, index, query])

  function changeOpen(next: boolean) {
    setOpen(next)
    if (!next) {
      setQuery('')
      setHighlighted(null)
    }
  }
  function choose(id: string) {
    changeOpen(false)
    onChoose(id)
  }
  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <TooltipProvider delay={300}>
        <Tooltip disabled={open}>
          <TooltipTrigger
            render={
              <DialogTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label="Find session"
                    aria-keyshortcuts="Control+K Meta+K"
                  />
                }
              />
            }
          >
            <Search size={16} />
          </TooltipTrigger>
          <TooltipContent>Find session (Ctrl/Cmd+K)</TooltipContent>
        </Tooltip>
      </TooltipProvider>
      <DialogContent size="wide" initialFocus={input}>
        <DialogTitle>Find session</DialogTitle>
        <SearchInput
          type="text"
          ref={input}
          role="combobox"
          aria-label="Search sessions"
          aria-autocomplete="list"
          aria-expanded="true"
          aria-controls={listId}
          aria-activedescendant={results.length ? listId + '-' + index : undefined}
          placeholder="Title, environment or repository"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value)
            setHighlighted(null)
          }}
          onKeyDown={(event) => {
            if (isComposing(event.nativeEvent) || !results.length) return
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
              event.preventDefault()
              const next = Math.max(
                0,
                Math.min(results.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)),
              )
              setHighlighted(results[next].id)
            } else if (event.key === 'Enter') {
              event.preventDefault()
              choose(results[index].id)
            }
          }}
        />
        {sessions.isLoading && <Notice>Loading sessions…</Notice>}
        {sessions.isError && <Notice tone="error">{sessions.error.message}</Notice>}
        {sessions.isSuccess && !results.length && (
          <Notice>{query.trim() ? 'No matching sessions.' : 'No sessions yet.'}</Notice>
        )}
        <SearchResultList
          id={listId}
          ref={resultList}
          role="listbox"
          aria-label="Matching sessions"
        >
          {results.map((session, i) => (
            <SearchResultItem
              type="button"
              role="option"
              aria-selected={i === index}
              tabIndex={-1}
              key={session.id}
              id={listId + '-' + i}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(session.id)}
            >
              <strong>{session.title}</strong>
              <small>
                {session.environmentName} · {session.repositories.join(', ')}
              </small>
            </SearchResultItem>
          ))}
        </SearchResultList>
      </DialogContent>
    </Dialog>
  )
}
