import { Download } from 'lucide-react'
import { useMemo } from 'react'
import { useSessionExport } from '@/application/history'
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
  const { snapshot, loading, error, reload } = useSessionExport(sessionId)
  const file = useMemo(() => (snapshot ? exportSession(snapshot) : undefined), [snapshot])
  if (error)
    return (
      <RetryNotice message={error} label="Retry export" retry={reload} />
    )
  if (loading || !file) return <Notice>Preparing Markdown…</Notice>
  const { filename, markdown } = file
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
