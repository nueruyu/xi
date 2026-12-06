import type { ReactNode } from 'react'

export function SettingsGroup({ children }: { children: ReactNode }) {
  return <div data-slot="settings-group">{children}</div>
}

export function SettingRow({
  label,
  leading,
  description,
  highlighted = false,
  children,
}: {
  label: ReactNode
  leading?: ReactNode
  description?: ReactNode
  highlighted?: boolean
  children?: ReactNode
}) {
  return (
    <div data-slot="setting-row" data-highlighted={highlighted || undefined}>
      <div data-slot="setting-label">
        {leading}
        <div>
          <span data-slot="setting-title">{label}</span>
          {description && <small>{description}</small>}
        </div>
      </div>
      {children && <div data-slot="setting-actions">{children}</div>}
    </div>
  )
}
