import type { ReactNode } from 'react'
import { ShieldQuestion } from 'lucide-react'
import { Button } from '../../ui/controls/index.js'
import { DialogClose, DialogContent, DialogTitle } from '../../ui/controls/index.js'
import { ScrollArea } from '../../ui/layout/index.js'

export function ApprovalList({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section className="publication-approvals" aria-label={label}>
      {children}
    </section>
  )
}

export function ApprovalCard({
  title,
  description,
  children,
}: {
  title: string
  description: ReactNode
  children: ReactNode
}) {
  return (
    <article className="publication-card">
      <ShieldQuestion size={17} aria-hidden="true" />
      <div className="approval-summary">
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      {children}
    </article>
  )
}

export function PermissionList({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="publication-grants">
      <summary>{title}</summary>
      <ul>{children}</ul>
    </details>
  )
}

export function PermissionItem({ children, action }: { children: ReactNode; action: ReactNode }) {
  return (
    <li>
      <span>{children}</span>
      {action}
    </li>
  )
}

export function ReviewDialog({
  title,
  children,
  actions,
  error,
}: {
  title: string
  children: ReactNode
  actions: ReactNode
  error?: ReactNode
}) {
  return (
    <DialogContent size="large" scroll="content" data-slot="review-popup" showCloseButton={false}>
      <header>
        <DialogTitle>{title}</DialogTitle>
        <DialogClose render={<Button size="sm" variant="outline" />}>Close</DialogClose>
      </header>
      <ScrollArea data-slot="review-body">{children}</ScrollArea>
      <footer>
        {error}
        <div className="publication-actions">{actions}</div>
      </footer>
    </DialogContent>
  )
}

export function RevisionRange({ before, after }: { before: string; after: string }) {
  return (
    <p className="review-revision">
      <code>{before}</code> → <code>{after}</code>
    </p>
  )
}
