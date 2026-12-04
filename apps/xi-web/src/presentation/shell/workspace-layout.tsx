import type { ReactNode } from 'react'

export function WorkspaceLayout({
  open,
  mobile,
  onDismiss,
  sidebar,
  toolbar,
  children,
}: {
  open: boolean
  mobile: boolean
  onDismiss: () => void
  sidebar: ReactNode
  toolbar: ReactNode
  children: ReactNode
}) {
  return (
    <div className={open ? 'frame' : 'frame sidebar-closed'}>
      {mobile && open && (
        <button
          className="sidebar-backdrop"
          type="button"
          tabIndex={-1}
          aria-label="Dismiss sessions sidebar"
          onClick={onDismiss}
        />
      )}
      {sidebar}
      <main className="main" inert={mobile && open}>
        {toolbar}
        {children}
      </main>
    </div>
  )
}
