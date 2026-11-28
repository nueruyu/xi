import { createContext, useContext, type ReactNode } from 'react'
import type { WorkbenchGateway } from './gateway'

const Gateway = createContext<WorkbenchGateway | null>(null)

export function WorkbenchProvider({
  gateway,
  children,
}: {
  gateway: WorkbenchGateway
  children: ReactNode
}) {
  return <Gateway.Provider value={gateway}>{children}</Gateway.Provider>
}

export function useWorkbenchGateway() {
  const gateway = useContext(Gateway)
  if (!gateway) throw new Error('Session gateway was not configured.')
  return gateway
}
