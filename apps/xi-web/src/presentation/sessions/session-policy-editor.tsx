import { Settings2 } from 'lucide-react'
import { useState } from 'react'
import { useRepositoryPolicy } from '@/application/session'
import { RepositoryPolicyInput } from '@/presentation/repository-policy'
import { Button } from '@/presentation/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/presentation/ui/dialog'

export function SessionPolicyEditor({ sessionId, repositories }: { sessionId: string; repositories: readonly string[] }) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<string>()
  const { query, save } = useRepositoryPolicy(sessionId, open)
  return <>
    <Button size="sm" variant="ghost" aria-label="Session repository policy" onClick={() => setOpen(true)}><Settings2 size={16} /></Button>
    <Dialog open={open} onOpenChange={next => { if (!save.isPending) { setOpen(next); if (!next) { setDraft(undefined); save.reset() } } }}>
      <DialogContent className="workbench-dialog environment-dialog">
        <DialogHeader><DialogTitle>Repository policy</DialogTitle>
          <DialogDescription>Session settings override matching entries from the environment.</DialogDescription></DialogHeader>
        {query.isPending && <p role="status">Loading settings…</p>}
        {query.error && <p role="alert">{query.error.message}</p>}
        {query.data && <form className="dialog-form" onSubmit={event => {
          event.preventDefault()
          if (draft === undefined || save.isPending) return
          save.mutate(draft, { onSuccess: () => { setDraft(undefined); setOpen(false) } })
        }}>
          <label>Environment at session creation<textarea rows={4} readOnly value={query.data.environment} placeholder="Using xi defaults" /></label>
          <RepositoryPolicyInput label="Session overrides (TOML)" repositories={repositories}
            value={draft ?? query.data.session} disabled={save.isPending} onChange={setDraft} />
          {save.error && <p role="alert">{save.error.message}</p>}
          <DialogFooter><DialogClose render={<Button type="button" variant="outline" disabled={save.isPending} />}>Close</DialogClose>
            <Button type="submit" disabled={draft === undefined || save.isPending}>Save changes</Button></DialogFooter>
        </form>}
      </DialogContent>
    </Dialog>
  </>
}
