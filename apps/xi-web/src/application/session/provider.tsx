import { createContext, useContext, type ReactNode } from 'react'
import type { SessionGateway } from './gateway'

const Gateway = createContext<SessionGateway | null>(null)

export function SessionProvider({
  gateway,
  children,
}: {
  gateway: SessionGateway
  children: ReactNode
}) {
  return <Gateway.Provider value={gateway}>{children}</Gateway.Provider>
}

export function useGateway() {
  const gateway = useContext(Gateway)
  if (!gateway) throw new Error('Session gateway was not configured.')
  return gateway
}
