import type { ReactNode } from 'react'

export function RepositoryChanges({
  repository,
  children,
}: {
  repository: string
  children: ReactNode
}) {
  return (
    <section className="diff">
      <h2>{repository}</h2>
      {children}
    </section>
  )
}
