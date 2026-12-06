import { useState, type ReactNode } from 'react'
import { Tooltip, TooltipContent, TooltipTrigger } from '../controls/index.js'

export function SettingsGroup({ children }: { children: ReactNode }) {
  return <div data-slot="settings-group">{children}</div>
}

function isControl(target: EventTarget) {
  return target instanceof Element && !!target.closest('button, input, select, textarea, a')
}

export function SettingRow({
  label,
  leading,
  description,
  details,
  highlighted = false,
  children,
}: {
  label: ReactNode
  leading?: ReactNode
  description?: ReactNode
  details?: ReactNode
  highlighted?: boolean
  children?: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const content = (
    <>
      <div data-slot="setting-label">
        {leading}
        <div>
          <span data-slot="setting-title">{label}</span>
          {description && <small>{description}</small>}
        </div>
      </div>
      {children && <div data-slot="setting-actions">{children}</div>}
    </>
  )
  if (!details)
    return (
      <div data-slot="setting-row" data-highlighted={highlighted || undefined}>
        {content}
      </div>
    )
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger
        render={<div />}
        data-slot="setting-row"
        data-highlighted={highlighted || undefined}
        tabIndex={0}
        delay={0}
        closeOnClick={false}
        onClick={(event) => {
          if (isControl(event.target)) setOpen(false)
        }}
        onPointerUp={(event) => {
          if (event.pointerType === 'touch' && !isControl(event.target)) {
            setOpen((value) => !value)
          }
        }}
      >
        {content}
      </TooltipTrigger>
      <TooltipContent variant="detail" align="end">
        {details}
      </TooltipContent>
    </Tooltip>
  )
}
