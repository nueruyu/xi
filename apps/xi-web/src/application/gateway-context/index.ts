import { useStore, type StoreApi } from 'zustand'
import type { EnvironmentDrafts } from '@/application/environment'
import { createContext, useContext } from 'react'
import type {
  EnvironmentGateway,
  SessionGateway,
  RunGateway,
  SessionHistoryGateway,
  PublicationGateway,
} from '@/application/ports'

interface Gateways {
  environmentDrafts: StoreApi<EnvironmentDrafts>
  environments: EnvironmentGateway
  sessions: SessionGateway
  runs: RunGateway
  history: SessionHistoryGateway
  publications: PublicationGateway
}

const context = createContext<Gateways | null>(null)
export const GatewayProvider = context.Provider

function useGateway<K extends keyof Gateways>(key: K): Gateways[K] {
  const gateways = useContext(context)
  if (!gateways) throw new Error('Missing gateway provider.')
  return gateways[key]
}

export const useEnvironmentGateway = () => useGateway('environments')
export const useSessionGateway = () => useGateway('sessions')
export const useRunGateway = () => useGateway('runs')
export const useSessionHistoryGateway = () => useGateway('history')
export const usePublicationGateway = () => useGateway('publications')
export const useEnvironmentDrafts = () => useStore(useGateway('environmentDrafts'))
