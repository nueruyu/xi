import { SessionNameInput } from './session-name-input'
import { Link } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useRef, type RefObject } from 'react'
import { useNewSession } from './use-session-management'
import {
  RetryNotice,
  Button,
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from 'coding-agent-ui'

export function NewSession({
  trigger,
  onCreated,
  onSetup,
}: {
  trigger: RefObject<HTMLButtonElement | null>
  onCreated: (id: string) => void
  onSetup: () => void
}) {
  const name = useRef<HTMLInputElement>(null)
  const { open, changeOpen, items, id, setSelection, environments, submit, pending, error } =
    useNewSession(onCreated)

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogTrigger ref={trigger} render={<Button variant="outline" className="new-session" />}>
        <Plus size={16} /> New session
      </DialogTrigger>
      <DialogContent className="workbench-dialog" initialFocus={name} showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>New session</DialogTitle>
          <DialogDescription>Choose the environment for this session.</DialogDescription>
        </DialogHeader>
        <form
          className="dialog-form"
          onSubmit={(event) => {
            event.preventDefault()
            submit(name.current?.value ?? '')
          }}
        >
          <SessionNameInput ref={name} placeholder="New session" disabled={pending} />
          <div className="dialog-field">
            <label id="session-environment-label">Environment</label>
            <Select
              items={items}
              value={id}
              onValueChange={setSelection}
              disabled={!items.length || pending}
            >
              <SelectTrigger aria-labelledby="session-environment-label">
                <SelectValue placeholder="Choose an environment" />
              </SelectTrigger>
              <SelectContent>
                {items.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {environments.isLoading && <p role="status">Loading environments…</p>}
          {environments.error && (
            <RetryNotice
              message={environments.error.message}
              label="Retry"
              retry={() => void environments.refetch()}
            />
          )}
          {environments.isSuccess && !items.length && (
            <Link
              to="/environments"
              onClick={() => {
                changeOpen(false)
                onSetup()
              }}
            >
              Set up an environment first
            </Link>
          )}
          {error && <p role="alert">{error}</p>}
          <DialogFooter>
            <DialogClose render={<Button type="button" variant="outline" disabled={pending} />}>
              Cancel
            </DialogClose>
            <Button type="submit" disabled={!id || pending}>
              {pending ? 'Creating…' : 'Create session'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
