import { createContext, useContext, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { EnvironmentGateway, EnvironmentInput } from './gateway'

const Gateway = createContext<EnvironmentGateway | null>(null)
const environmentsKey = ['environments'] as const

export function EnvironmentProvider({
  gateway,
  children,
}: {
  gateway: EnvironmentGateway
  children: ReactNode
}) {
  return <Gateway.Provider value={gateway}>{children}</Gateway.Provider>
}

function useGateway() {
  const gateway = useContext(Gateway)
  if (!gateway) throw new Error('Environment gateway was not configured.')
  return gateway
}

export function useEnvironments() {
  const gateway = useGateway()
  return useQuery({ queryKey: environmentsKey, queryFn: () => gateway.listEnvironments() })
}

export function useSaveEnvironment() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ input, id }: { input: EnvironmentInput; id?: string }) =>
      gateway.saveEnvironment(input, id),
    onSuccess: () => client.invalidateQueries({ queryKey: environmentsKey }),
  })
}
