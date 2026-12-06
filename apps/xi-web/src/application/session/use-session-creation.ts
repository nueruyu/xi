import { useCreateSession } from '@/application/queries'

export function useSessionCreation() {
  const mutation = useCreateSession()

  function create(environmentId: string, title: string, onCreated: (id: string) => void) {
    if (!environmentId || mutation.isPending) return
    mutation.mutate(
      { environmentId, title },
      { onSuccess: (session) => onCreated(session.id) },
    )
  }

  return {
    create,
    creating: mutation.isPending,
    error: mutation.error?.message,
    reset: () => mutation.reset(),
  }
}
