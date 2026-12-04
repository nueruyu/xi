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
  Field,
  Form,
  Notice,
  Grid,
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
      <DialogContent initialFocus={name} showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>New session</DialogTitle>
          <DialogDescription>Choose the environment for this session.</DialogDescription>
        </DialogHeader>
        <Form
          onSubmit={(event) => {
            event.preventDefault()
            submit(name.current?.value ?? '')
          }}
        >
          <SessionNameInput ref={name} placeholder="New session" disabled={pending} />
          <Grid gap="xs">
            <Field id="session-environment-label">Environment</Field>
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
          </Grid>
          {environments.isLoading && <Notice>Loading environments…</Notice>}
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
          {error && <Notice tone="error">{error}</Notice>}
          <DialogFooter>
            <DialogClose render={<Button type="button" variant="outline" disabled={pending} />}>
              Cancel
            </DialogClose>
            <Button type="submit" disabled={!id || pending}>
              {pending ? 'Creating…' : 'Create session'}
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
