import type { ReactNode } from 'react'

export function Text({
  as: Tag = 'span',
  tone = 'default',
  children,
}: {
  as?: 'span' | 'p'
  tone?: 'default' | 'muted'
  children: ReactNode
}) {
  return <Tag className={tone === 'muted' ? 'quiet' : undefined}>{children}</Tag>
}
