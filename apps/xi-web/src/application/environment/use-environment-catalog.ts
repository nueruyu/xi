import { useEnvironments } from '@/application/queries'

export function useEnvironmentCatalog() {
  const query = useEnvironments()
  return {
    items: query.data ?? [],
    loaded: query.isSuccess,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
