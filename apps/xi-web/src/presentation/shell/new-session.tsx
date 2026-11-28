import { Link } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useRef, useState, type RefObject } from 'react'
import { useEnvironments } from '@/application/environment'
import { useCreateSession } from '@/application/session'
import { Button } from '@/presentation/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/presentation/ui/dialog'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/presentation/ui/select'

export function NewSession({ trigger, onCreated, onSetup }: {
  trigger: RefObject<HTMLButtonElement | null>
  onCreated: (id: string) => void
  onSetup: () => void
}) {
  const [open, setOpen] = useState(false)
  const [selection, setSelection] = useState<string | null>(null)
  const name = useRef<HTMLInputElement>(null)
  const environments = useEnvironments()
  const create = useCreateSession()
  const items = (environments.data ?? []).map(env => ({ value: env.id, label: env.name }))
  const id = items.find(item => item.value === selection)?.value ?? (items.length === 1 ? items[0].value : null)

  return <Dialog open={open} onOpenChange={next => {
    if (create.isPending) return
    if (next) { create.reset(); setSelection(null) }
    setOpen(next)
  }}>
    <DialogTrigger ref={trigger} render={<Button className="new-session" />}><Plus size={16} /> New session</DialogTrigger>
    <DialogContent className="workbench-dialog" initialFocus={name} showCloseButton={false}>
      <DialogHeader><DialogTitle>New session</DialogTitle>
        <DialogDescription>Choose the environment for this session.</DialogDescription></DialogHeader>
      <form className="dialog-form" onSubmit={event => {
        event.preventDefault()
        if (!id || create.isPending) return
        create.mutate({ environmentId: id, title: name.current?.value ?? '' }, { onSuccess: session => {
          setOpen(false)
          onCreated(session.id)
        } })
      }}>
        <label>Session name<input ref={name} name="title" pattern="[\s\S]{0,200}" title="Use up to 200 characters." placeholder="New session" disabled={create.isPending} /></label>
        <div className="dialog-field"><label id="session-environment-label">Environment</label>
          <Select items={items} value={id} onValueChange={setSelection} disabled={!items.length || create.isPending}>
            <SelectTrigger aria-labelledby="session-environment-label"><SelectValue placeholder="Choose an environment" /></SelectTrigger>
            <SelectContent>{items.map(item => <SelectItem key={item.value} value={item.value}>{item.label}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        {environments.isLoading && <p role="status">Loading environments…</p>}
        {environments.error && <div role="alert">{environments.error.message} <Button type="button" variant="outline" size="sm" onClick={() => void environments.refetch()}>Retry</Button></div>}
        {environments.isSuccess && !items.length && <Link to="/environments" onClick={() => { setOpen(false); onSetup() }}>Set up an environment first</Link>}
        {create.error && <p role="alert">{create.error.message}</p>}
        <DialogFooter><DialogClose render={<Button type="button" variant="outline" disabled={create.isPending} />}>Cancel</DialogClose>
          <Button type="submit" disabled={!id || create.isPending}>{create.isPending ? 'Creating…' : 'Create session'}</Button></DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
}
