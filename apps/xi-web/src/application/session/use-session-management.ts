import { useState } from 'react'
import { useEnvironments } from '@/application/environment'
import type { Session } from '@/domain/session'
import { useCreateSession, useDeleteSession, useRenameSession } from './session-queries'

export function useNewSession(onCreated: (id: string) => void) {
  const [open, setOpen] = useState(false)
  const [selection, setSelection] = useState<string | null>(null)
  const environments = useEnvironments()
  const create = useCreateSession()
  const items = (environments.data ?? []).map((env) => ({ value: env.id, label: env.name }))
  const id =
    items.find((item) => item.value === selection)?.value ??
    (items.length === 1 ? items[0].value : null)

  function changeOpen(next: boolean) {
    if (create.isPending) return
    if (next) {
      create.reset()
      setSelection(null)
    }
    setOpen(next)
  }

  function submit(title: string) {
    if (!id || create.isPending) return
    create.mutate(
      { environmentId: id, title },
      {
        onSuccess: (session) => {
          setOpen(false)
          onCreated(session.id)
        },
      },
    )
  }

  return {
    open,
    changeOpen,
    items,
    id,
    setSelection,
    environments,
    submit,
    pending: create.isPending,
    error: create.error?.message,
  }
}

export function useSessionManagement(session: Session, onDeleted: (id: string) => void) {
  const remove = useDeleteSession()
  const rename = useRenameSession()
  const [renaming, setRenaming] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [title, setTitle] = useState('')
  const canRename = Boolean(title.trim()) && !rename.isPending

  return {
    renaming,
    confirming,
    title,
    setTitle,
    canRename,
    renamingPending: rename.isPending,
    renameError: rename.error?.message,
    deletingPending: remove.isPending,
    deleteError: remove.error?.message,
    changeRenaming: (open: boolean) => {
      if (!rename.isPending) setRenaming(open)
    },
    changeConfirming: (open: boolean) => {
      if (!remove.isPending) setConfirming(open)
    },
    startRename: () => {
      rename.reset()
      setTitle(session.title)
      setRenaming(true)
    },
    startDelete: () => {
      remove.reset()
      setConfirming(true)
    },
    submitRename: () => {
      if (canRename)
        rename.mutate({ id: session.id, title }, { onSuccess: () => setRenaming(false) })
    },
    submitDelete: () => {
      if (remove.isPending) return
      void remove
        .mutateAsync(session.id)
        .then(() => {
          setConfirming(false)
          onDeleted(session.id)
        })
        .catch(() => {
          /* The dialog shows the mutation error. */
        })
    },
  }
}
