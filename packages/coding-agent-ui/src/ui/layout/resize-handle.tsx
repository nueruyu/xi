import type { ControlProps } from '../foundation/index.js'
import { useRef, type ComponentProps } from 'react'

const resizeStep = 16

type ResizeHandleProps = Omit<ControlProps<ComponentProps<'div'>>, 'onResize'> & {
  value: number
  min: number
  max: number
  side: 'start' | 'end'
  onResize: (width: number) => void
  onCommit: (width: number) => void
  onCancel: () => void
}

export function ResizeHandle({
  value,
  min,
  max,
  side,
  onResize,
  onCommit,
  onCancel,
  ...props
}: ResizeHandleProps) {
  const drag = useRef<{ x: number; width: number } | null>(null)
  const direction = side === 'start' ? 1 : -1
  const clamp = (width: number) => Math.max(min, Math.min(max, Math.round(width)))
  function dragValue(x: number) {
    const start = drag.current
    return start ? clamp(start.width + direction * (x - start.x)) : value
  }

  return (
    <div
      data-slot="resize-handle"
      role="separator"
      tabIndex={0}
      aria-orientation="vertical"
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={value}
      aria-valuetext={value + ' pixels'}
      className="ui-resize-handle"
      onPointerDown={(event) => {
        if (!event.isPrimary || event.button !== 0) return
        drag.current = { x: event.clientX, width: value }
        event.currentTarget.setPointerCapture(event.pointerId)
      }}
      onPointerMove={(event) => {
        if (drag.current && event.currentTarget.hasPointerCapture(event.pointerId))
          onResize(dragValue(event.clientX))
      }}
      onPointerUp={(event) => {
        if (drag.current && event.currentTarget.hasPointerCapture(event.pointerId)) {
          onCommit(dragValue(event.clientX))
          event.currentTarget.releasePointerCapture(event.pointerId)
        }
      }}
      onLostPointerCapture={() => {
        drag.current = null
        onCancel()
      }}
      onKeyDown={(event) => {
        const next = {
          ArrowLeft: value - direction * resizeStep,
          ArrowRight: value + direction * resizeStep,
          Home: min,
          End: max,
        }
        if (!Object.hasOwn(next, event.key)) return
        event.preventDefault()
        onCommit(clamp(next[event.key as keyof typeof next]))
      }}
      {...props}
    />
  )
}
