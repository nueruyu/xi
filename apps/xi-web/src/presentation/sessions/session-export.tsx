import { Download } from 'lucide-react'
import { useSessionExportQuery } from '@/application/queries'
import { exportSession } from './session-export-markdown'
import {
  Button,
  CopyButton,
  DialogDescription,
  DialogFooter,
  DialogTitle,
  RetryNotice,
  Notice,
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
  const query = useSessionExportQuery(sessionId, exportSession)
  if (query.isError)
    return (
      <RetryNotice
        message={query.error.message}
        label="Retry export"
        retry={() => void query.refetch()}
      />
    )
  if (query.isFetching || !query.data) return <Notice>Preparing Markdown…</Notice>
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
  return (
    <>
      <DialogTitle>Export session</DialogTitle>
      <DialogDescription>
        All runs, messages, tool calls, and recorded results as Markdown.
      </DialogDescription>
      <ExportActions sessionId={sessionId} />
    </>
  )
}
