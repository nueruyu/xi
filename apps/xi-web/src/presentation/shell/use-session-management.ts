import { useState } from 'react'
import type { Session } from '@/domain/session'
import { useEnvironmentCatalog } from '@/application/environment'
import { useSessionCreation, useSessionManagement } from '@/application/session'

export function useNewSession(onCreated: (id: string) => void) {
  const [open, setOpen] = useState(false)
  const [selection, setSelection] = useState<string | null>(null)
  const environments = useEnvironmentCatalog()
  const creation = useSessionCreation()
  const items = environments.items.map((env) => ({ value: env.id, label: env.name }))
  const id =
    items.find((item) => item.value === selection)?.value ??
    (items.length === 1 ? items[0].value : null)

  function changeOpen(next: boolean) {
    if (creation.creating) return
    if (next) {
      creation.reset()
      setSelection(null)
    }
    setOpen(next)
  }

  function submit(title: string) {
    if (!id) return
    creation.create(id, title, (sessionId) => {
      setOpen(false)
      onCreated(sessionId)
    })
  }

  return {
    open,
    changeOpen,
    items,
    id,
    setSelection,
    environments,
    submit,
    pending: creation.creating,
    error: creation.error,
  }
}

export function useSessionMenu(session: Session, onDeleted: (id: string) => void) {
  const management = useSessionManagement(session.id)
  const [renaming, setRenaming] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [title, setTitle] = useState('')

  return {
    renaming,
    confirming,
    title,
    setTitle,
    canRename: management.canRename(title),
    renamingPending: management.renaming,
    renameError: management.renameError,
    deletingPending: management.deleting,
    deleteError: management.deleteError,
    changeRenaming: (open: boolean) => {
      if (!management.renaming) setRenaming(open)
    },
    changeConfirming: (open: boolean) => {
      if (!management.deleting) setConfirming(open)
    },
    startRename: () => {
      management.resetRename()
      setTitle(session.title)
      setRenaming(true)
    },
    startDelete: () => {
      management.resetDelete()
      setConfirming(true)
    },
    submitRename: () => management.renameSession(title, () => setRenaming(false)),
    submitDelete: async () => {
      if (!(await management.deleteSession())) return
      setConfirming(false)
      onDeleted(session.id)
    },
  }
}
