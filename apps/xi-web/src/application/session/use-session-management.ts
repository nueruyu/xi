import { useDeleteSession, useRenameSession } from '@/application/queries'

export function useSessionManagement(id: string) {
  const rename = useRenameSession()
  const remove = useDeleteSession()

  function canRename(title: string) {
    return Boolean(title.trim()) && !rename.isPending
  }

  function renameSession(title: string, onRenamed?: () => void) {
    if (!canRename(title)) return
    rename.mutate({ id, title }, { onSuccess: onRenamed })
  }

  async function deleteSession(): Promise<boolean> {
    if (remove.isPending) return false
    try {
      await remove.mutateAsync(id)
      return true
    } catch {
      return false
    }
  }

  return {
    canRename,
    renameSession,
    deleteSession,
    renaming: rename.isPending,
    deleting: remove.isPending,
    renameError: rename.error?.message,
    deleteError: remove.error?.message,
    resetRename: () => rename.reset(),
    resetDelete: () => remove.reset(),
  }
}
