import type { ReactNode } from 'react'
import { FolderClosed } from 'lucide-react'

export function SessionGroup({ name, children }: { name: string; children: ReactNode }) {
  return (
    <section className="session-group">
      <h2 title={name}>
        <FolderClosed size={14} />
        {name}
      </h2>
      {children}
    </section>
  )
}
