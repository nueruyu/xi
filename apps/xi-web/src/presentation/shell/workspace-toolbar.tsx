import { createContext, useContext, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

export const ToolbarContext = createContext<HTMLDivElement | null>(null)

export function WorkspaceToolbar({ children }: { children: ReactNode }) {
  const slot = useContext(ToolbarContext)
  return slot && createPortal(children, slot)
}
