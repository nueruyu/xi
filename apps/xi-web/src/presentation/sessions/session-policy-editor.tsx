import type { RefObject } from 'react'
import type { useSessionPolicyEditor } from '@/application/session'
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
  editor,
  finalFocus,
  repositories,
}: {
  editor: ReturnType<typeof useSessionPolicyEditor>
  finalFocus: RefObject<HTMLButtonElement | null>
  repositories: readonly string[]
}) {
  const { open, changeOpen, query, setDraft, canSave, submit, saving, error, text } = editor
  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent finalFocus={finalFocus} className="workbench-dialog environment-dialog">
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
  )
}
