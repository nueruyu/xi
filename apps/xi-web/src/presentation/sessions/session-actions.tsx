import { Ellipsis, FileOutput, Gauge, Settings2 } from 'lucide-react'
import { useRef, useState } from 'react'
import {
  Button,
  Dialog,
  DialogContent,
  DialogTitle,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from 'coding-agent-ui'
import { useSessionPolicyEditor } from '@/application/session'
import type { ModelUsage } from '@/domain/run'
import { SessionExport } from './session-export'
import { SessionPolicyEditor } from './session-policy-editor'
import { UsageDetails } from './model-usage'

export function SessionActions({
  sessionId,
  repositories,
  hasRuns,
  usage,
  missing,
}: {
  sessionId: string
  repositories: readonly string[]
  hasRuns: boolean
  usage?: ModelUsage
  missing?: number
}) {
  const trigger = useRef<HTMLButtonElement>(null)
  const [dialog, setDialog] = useState<'export' | 'usage' | null>(null)
  const policy = useSessionPolicyEditor(sessionId)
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
          <DropdownMenuItem onClick={() => setDialog('export')}>
            <FileOutput /> Export session
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => policy.changeOpen(true)}>
            <Settings2 /> Session environment policy
          </DropdownMenuItem>
          {hasRuns && (
            <DropdownMenuItem onClick={() => setDialog('usage')}>
              <Gauge /> Session usage
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <SessionPolicyEditor editor={policy} repositories={repositories} finalFocus={trigger} />
      <Dialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) setDialog(null)
        }}
      >
        <DialogContent className="workbench-dialog" finalFocus={trigger}>
          {dialog === 'export' ? (
            <SessionExport sessionId={sessionId} />
          ) : (
            <>
              <DialogTitle>Session usage</DialogTitle>
              <UsageDetails scope="Session" usage={usage} missing={missing} />
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
