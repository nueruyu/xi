import { Ellipsis, Trash2 } from 'lucide-react'
import { useRef, useState, type RefObject } from 'react'
import { useDeleteSession } from '@/application/sessions'
import type { Session } from '@/domain/session'
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from '@/presentation/ui/alert-dialog'
import { Button } from '@/presentation/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/presentation/ui/dropdown-menu'

export function SessionMenu({
  session, fallbackFocus, onDeleted,
}: {
  session: Session
  fallbackFocus: RefObject<HTMLButtonElement | null>
  onDeleted: (id: string) => void
}) {
  const trigger = useRef<HTMLButtonElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const remove = useDeleteSession()
  const [confirming, setConfirming] = useState(false)

  return <>
    <DropdownMenu>
      <DropdownMenuTrigger
        ref={trigger}
        aria-label={`Options for ${session.title}`}
        render={<Button variant="ghost" size="icon-sm" className="mr-1" />}
      >
        <Ellipsis size={16} />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-max">
        <DropdownMenuItem variant="destructive" onClick={() => {
          remove.reset()
          setConfirming(true)
        }}>
          <Trash2 /> Delete session
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
    <AlertDialog open={confirming} onOpenChange={(open) => {
      if (!remove.isPending) setConfirming(open)
    }}>
      <AlertDialogContent
        className="w-[calc(100%-2rem)]"
        initialFocus={cancel}
        finalFocus={() => trigger.current?.isConnected ? trigger.current : fallbackFocus.current}
      >
        <AlertDialogHeader>
          <AlertDialogTitle className="wrap-anywhere">Delete {session.title}?</AlertDialogTitle>
          <AlertDialogDescription>
            This permanently removes the session, its conversation history, and its workspace.
            Branches and pull requests already pushed to GitHub will stay.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {remove.error && <p role="alert">{remove.error.message}</p>}
        <AlertDialogFooter>
          <AlertDialogCancel ref={cancel} disabled={remove.isPending}>Cancel</AlertDialogCancel>
          <AlertDialogAction variant="destructive" aria-disabled={remove.isPending} onClick={() => {
            if (remove.isPending) return
            void remove.mutateAsync(session.id).then(() => {
              setConfirming(false)
              onDeleted(session.id)
              fallbackFocus.current?.focus()
            }).catch(() => {
              // The mutation error stays visible in the dialog.
            })
          }}>
            {remove.isPending ? 'Deleting…' : 'Delete session'}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  </>
}
