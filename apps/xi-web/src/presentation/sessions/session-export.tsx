import { Download, FileOutput } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useFullSessionSnapshot } from '@/application/history'
import {
  Button,
  CopyButton,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
  DialogTrigger,
  RetryNotice,
} from 'coding-agent-ui'
import { sessionMarkdown } from './session-markdown'

function downloadMarkdown(id: string, markdown: string) {
  const url = URL.createObjectURL(new Blob([markdown], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `xi-session-${id}.md`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}

function ExportActions({ sessionId }: { sessionId: string }) {
  const query = useFullSessionSnapshot(sessionId)
  const markdown = useMemo(() => query.data && sessionMarkdown(query.data), [query.data])
  if (query.isError)
    return (
      <RetryNotice
        message={query.error.message}
        label="Retry export"
        retry={() => void query.refetch()}
      />
    )
  if (query.isFetching || markdown === undefined) return <p role="status">Preparing Markdown…</p>
  return (
    <DialogFooter>
      <CopyButton label="Copy Markdown" text={markdown} showLabel />
      <Button onClick={() => downloadMarkdown(sessionId, markdown)}>
        <Download /> Download .md
      </Button>
    </DialogFooter>
  )
}

export function SessionExport({ sessionId }: { sessionId: string }) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button size="sm" variant="ghost" aria-label="Export session" title="Export session" />
        }
      >
        <FileOutput size={16} />
      </DialogTrigger>
      <DialogContent className="workbench-dialog">
        <DialogTitle>Export session</DialogTitle>
        <DialogDescription>
          All runs, messages, tool calls, and recorded results as Markdown.
        </DialogDescription>
        {open && <ExportActions sessionId={sessionId} />}
      </DialogContent>
    </Dialog>
  )
}
