import { Popover } from '@base-ui/react/popover'
import type { ReactNode } from 'react'

export function DetailMarker({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Popover.Root>
      <Popover.Trigger
        type="button"
        aria-label={label}
        openOnHover
        delay={0}
        closeDelay={120}
        data-slot="detail-marker"
      >
        <span aria-hidden="true" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner side="top" align="end" sideOffset={8} className="isolate z-50">
          <Popover.Popup data-slot="detail-popover" aria-label={label}>
            {children}
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
