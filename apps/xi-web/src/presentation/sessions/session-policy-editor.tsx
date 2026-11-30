import { Settings2 } from 'lucide-react'
import { useSessionPolicyEditor } from '@/application/session'
import { EnvironmentPolicyInput } from '@/presentation/environment-policy'
import {
  Button,
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from 'coding-agent-ui'

export function SessionPolicyEditor({
  sessionId,
  repositories,
}: {
  sessionId: string
  repositories: readonly string[]
}) {
  const { open, changeOpen, query, setDraft, canSave, submit, saving, error, text } =
    useSessionPolicyEditor(sessionId)
  return (
    <>
      <Button
        size="sm"
        variant="ghost"
        aria-label="Session environment policy"
        onClick={() => changeOpen(true)}
      >
        <Settings2 size={16} />
      </Button>
      <Dialog open={open} onOpenChange={changeOpen}>
        <DialogContent className="workbench-dialog environment-dialog">
          <DialogHeader>
            <DialogTitle>Environment policy</DialogTitle>
            <DialogDescription>Policy changes take effect on the next run.</DialogDescription>
          </DialogHeader>
          {query.isPending && <p role="status">Loading settings…</p>}
          {query.error && <p role="alert">{query.error.message}</p>}
          {query.data && (
            <form
              className="dialog-form"
              onSubmit={(event) => {
                event.preventDefault()
                submit()
              }}
            >
              <label>
                Environment at session creation
                <textarea
                  rows={4}
                  readOnly
                  value={query.data.environment}
                  placeholder="Using xi defaults"
                />
              </label>
              <EnvironmentPolicyInput
                label="Session overrides (TOML)"
                repositories={repositories}
                value={text}
                inheritedHosts={query.data.inheritedHosts}
                inheritedPolicy={query.data.environment}
                disabled={saving}
                onChange={setDraft}
              />
              {error && <p role="alert">{error}</p>}
              <DialogFooter>
                <DialogClose render={<Button type="button" variant="outline" disabled={saving} />}>
                  Close
                </DialogClose>
                <Button type="submit" disabled={!canSave}>
                  Save changes
                </Button>
              </DialogFooter>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
