import { SessionNameInput } from './session-name-input'
import { Ellipsis, Pencil, Trash2 } from 'lucide-react'
import { useRef, type RefObject } from 'react'
import { useSessionManagement } from './use-session-management'
import type { Session } from '@/domain/session'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  Button,
  Dialog,
  DialogClose,
  DialogContent,
  DialogFooter,
  DialogTitle,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from 'coding-agent-ui'

export function SessionMenu({
  session,
  fallbackFocus,
  onDeleted,
}: {
  session: Session
  fallbackFocus: RefObject<HTMLButtonElement | null>
  onDeleted: (id: string) => void
}) {
  const trigger = useRef<HTMLButtonElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const nameInput = useRef<HTMLInputElement>(null)
  const management = useSessionManagement(session, (id) => {
    onDeleted(id)
    fallbackFocus.current?.focus()
  })

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          ref={trigger}
          aria-label={`Options for ${session.title}`}
          render={<Button variant="ghost" size="icon-sm" className="mr-1" />}
        >
          <Ellipsis size={16} />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-max">
          <DropdownMenuItem onClick={management.startRename}>
            <Pencil /> Rename session
          </DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onClick={management.startDelete}>
            <Trash2 /> Delete session
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog open={management.renaming} onOpenChange={management.changeRenaming}>
        <DialogContent
          className="workbench-dialog"
          initialFocus={nameInput}
          finalFocus={trigger}
          showCloseButton={false}
        >
          <DialogTitle>Rename session</DialogTitle>
          <form
            className="dialog-form"
            onSubmit={(event) => {
              event.preventDefault()
              management.submitRename()
            }}
          >
            <SessionNameInput
              ref={nameInput}
              value={management.title}
              required
              onFocus={(event) => event.currentTarget.select()}
              onChange={(event) => management.setTitle(event.target.value)}
              disabled={management.renamingPending}
            />
            {management.renameError && <p role="alert">{management.renameError}</p>}
            <DialogFooter>
              <DialogClose
                render={
                  <Button variant="outline" type="button" disabled={management.renamingPending} />
                }
              >
                Cancel
              </DialogClose>
              <Button type="submit" disabled={!management.canRename}>
                Save name
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      <AlertDialog open={management.confirming} onOpenChange={management.changeConfirming}>
        <AlertDialogContent
          className="w-[calc(100%-2rem)]"
          initialFocus={cancel}
          finalFocus={() =>
            trigger.current?.isConnected ? trigger.current : fallbackFocus.current
          }
        >
          <AlertDialogHeader>
            <AlertDialogTitle className="wrap-anywhere">Delete {session.title}?</AlertDialogTitle>
            <AlertDialogDescription>
              This permanently removes the session, its conversation history, and its workspace.
              Branches and pull requests already pushed to GitHub will stay.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {management.deleteError && <p role="alert">{management.deleteError}</p>}
          <AlertDialogFooter>
            <AlertDialogCancel ref={cancel} disabled={management.deletingPending}>
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              aria-disabled={management.deletingPending}
              onClick={management.submitDelete}
            >
              {management.deletingPending ? 'Deleting…' : 'Delete session'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
