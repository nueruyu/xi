import { Download, FileOutput } from 'lucide-react'
import { useState } from 'react'
import { useSessionExport } from '@/application/history'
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

function downloadMarkdown(filename: string, markdown: string) {
  const url = URL.createObjectURL(new Blob([markdown], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}

function ExportActions({ sessionId }: { sessionId: string }) {
  const query = useSessionExport(sessionId)
  if (query.isError)
    return (
      <RetryNotice
        message={query.error.message}
        label="Retry export"
        retry={() => void query.refetch()}
      />
    )
  if (query.isFetching || !query.data) return <p role="status">Preparing Markdown…</p>
  const { filename, markdown } = query.data
  return (
    <DialogFooter>
      <CopyButton label="Copy Markdown" text={markdown} showLabel />
      <Button onClick={() => downloadMarkdown(filename, markdown)}>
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
