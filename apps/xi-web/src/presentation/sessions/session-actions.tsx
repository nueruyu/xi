import { Ellipsis, FileOutput } from 'lucide-react'
import { useRef, useState } from 'react'
import {
  Button,
  Dialog,
  DialogContent,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from 'coding-agent-ui'
import { SessionExport } from './session-export'

export function SessionActions({ sessionId }: { sessionId: string }) {
  const trigger = useRef<HTMLButtonElement>(null)
  const [exportOpen, setExportOpen] = useState(false)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          ref={trigger}
          aria-label="Session actions"
          render={<Button variant="ghost" size="icon-sm" />}
        >
          <Ellipsis />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onClick={() => setExportOpen(true)}>
            <FileOutput /> Export session
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog open={exportOpen} onOpenChange={setExportOpen}>
        <DialogContent className="workbench-dialog" finalFocus={trigger}>
          <SessionExport sessionId={sessionId} />
        </DialogContent>
      </Dialog>
    </>
  )
}
