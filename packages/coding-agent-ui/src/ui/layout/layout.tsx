import type { ControlProps } from '../foundation/index.js'
import type { ComponentProps } from 'react'
import { cn } from '../foundation/index.js'

const gaps = {
  none: 'gap-0',
  xs: 'gap-1',
  sm: 'gap-2',
  md: 'gap-3',
  lg: 'gap-4',
  xl: 'gap-6',
} as const

const alignment = {
  start: 'items-start',
  center: 'items-center',
  end: 'items-end',
  stretch: 'items-stretch',
} as const

const justification = {
  start: 'justify-start',
  center: 'justify-center',
  end: 'justify-end',
  between: 'justify-between',
} as const

type LayoutProps = ControlProps<ComponentProps<'div'>> & {
  gap?: keyof typeof gaps
  align?: keyof typeof alignment
  justify?: keyof typeof justification
}

export function Stack({ gap = 'md', align, justify, ...props }: LayoutProps) {
  return (
    <div
      data-slot="stack"
      className={cn(
        'flex min-w-0 min-h-0 flex-col',
        gaps[gap],
        align && alignment[align],
        justify && justification[justify],
      )}
      {...props}
    />
  )
}

export function Row({
  gap = 'sm',
  align = 'center',
  justify,
  wrap = false,
  ...props
}: LayoutProps & { wrap?: boolean }) {
  return (
    <div
      data-slot="row"
      className={cn(
        'flex min-w-0',
        gaps[gap],
        alignment[align],
        justify && justification[justify],
        wrap && 'flex-wrap',
      )}
      {...props}
    />
  )
}

export function Grid({
  gap = 'md',
  ...props
}: ControlProps<ComponentProps<'div'>> & {
  gap?: keyof typeof gaps
}) {
  return (
    <div
      data-slot="grid"
      className={cn('grid min-w-0 grid-cols-1 content-start', gaps[gap])}
      {...props}
    />
  )
}

export function ScrollArea({ ...props }: ControlProps<ComponentProps<'div'>>) {
  return (
    <div
      data-slot="scroll-area"
      className="min-w-0 min-h-0 overflow-auto overscroll-contain"
      {...props}
    />
  )
}

export function Container({ ...props }: ControlProps<ComponentProps<'div'>>) {
  return (
    <div data-slot="container" className="mx-auto w-full max-w-[1080px] px-4 sm:px-8" {...props} />
  )
}

export function Separator({ ...props }: ControlProps<ComponentProps<'hr'>>) {
  return <hr className="border-0 border-t border-border" {...props} />
}

export function Spacer() {
  return <span aria-hidden="true" className="flex-1" />
}
