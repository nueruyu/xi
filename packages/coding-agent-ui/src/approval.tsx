import type { ReactNode } from 'react'
import { ShieldQuestion } from 'lucide-react'
import { Button } from './button.js'
import { DialogClose, DialogContent, DialogTitle } from './dialog.js'
import { ScrollArea } from './layout.js'
import { DescriptionList } from './panel.js'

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
    <DialogContent size="large" scroll="content" className="review-popup" showCloseButton={false}>
      <header>
        <DialogTitle>{title}</DialogTitle>
        <DialogClose render={<Button size="sm" variant="outline" />}>Close</DialogClose>
      </header>
      <ScrollArea className="review-body">{children}</ScrollArea>
      <footer>
        {error}
        <div className="publication-actions">{actions}</div>
      </footer>
    </DialogContent>
  )
}

export function ReviewFields({ children }: { children: ReactNode }) {
  return <DescriptionList className="proposal-fields">{children}</DescriptionList>
}

export function RevisionRange({ before, after }: { before: string; after: string }) {
  return (
    <p className="review-revision">
      <code>{before}</code> → <code>{after}</code>
    </p>
  )
}

export function ReviewChanges({ children }: { children: ReactNode }) {
  return <div aria-label="Proposed changes">{children}</div>
}
