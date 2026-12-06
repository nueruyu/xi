import { Popover } from '@base-ui/react/popover'
import type { ReactNode } from 'react'

export function DetailPopover({
  label,
  trigger,
  children,
}: {
  label: string
  trigger: ReactNode
  children: ReactNode
}) {
  return (
    <Popover.Root>
      <Popover.Trigger type="button" aria-label={label} data-slot="detail-trigger">
        {trigger}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner side="top" align="start" sideOffset={8} className="isolate z-50">
          <Popover.Popup data-slot="detail-popover" aria-label={label}>
            {children}
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
