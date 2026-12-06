import type { ControlProps } from '../foundation/index.js'
import { XIcon } from 'lucide-react'
import * as React from 'react'
import { Dialog as DialogPrimitive } from '@base-ui/react/dialog'
import { cn } from '../foundation/index.js'

import { Button } from './button.js'

function Dialog({ ...props }: ControlProps<DialogPrimitive.Root.Props>) {
  return <DialogPrimitive.Root data-slot="dialog" {...props} />
}

function DialogTrigger({ ...props }: ControlProps<DialogPrimitive.Trigger.Props>) {
  return <DialogPrimitive.Trigger data-slot="dialog-trigger" {...props} />
}

function DialogPortal({ ...props }: ControlProps<DialogPrimitive.Portal.Props>) {
  return <DialogPrimitive.Portal data-slot="dialog-portal" {...props} />
}

function DialogClose({ ...props }: ControlProps<DialogPrimitive.Close.Props>) {
  return <DialogPrimitive.Close data-slot="dialog-close" {...props} />
}

function DialogOverlay({ ...props }: ControlProps<DialogPrimitive.Backdrop.Props>) {
  return (
    <DialogPrimitive.Backdrop data-slot="dialog-overlay" className="modal-backdrop" {...props} />
  )
}

const DialogPopup = DialogPrimitive.Popup

function DialogContent({
  children,
  showCloseButton = true,
  size = 'default',
  scroll = 'dialog',
  ...props
}: ControlProps<DialogPrimitive.Popup.Props> & {
  showCloseButton?: boolean
  size?: 'default' | 'wide' | 'large' | 'workspace'
  scroll?: 'dialog' | 'content'
}) {
  return (
    <DialogPortal>
      <DialogOverlay />
      <DialogPopup
        data-slot="dialog-content"
        data-size={size}
        data-scroll={scroll}
        className={cn(
          'fixed top-1/2 left-1/2 z-50 grid w-full max-w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 gap-4 rounded-xl bg-popover p-4 text-sm text-popover-foreground ring-1 ring-foreground/10 duration-100 outline-none sm:max-w-sm data-open:animate-in data-open:fade-in-0 data-open:zoom-in-98 data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-98',
          size === 'wide' && 'max-w-[calc(100%-24px)] sm:max-w-lg',
          size === 'large' && 'w-[calc(100%-24px)] max-w-[800px] sm:max-w-[800px]',
          size === 'workspace' && 'w-[calc(100%-24px)] max-w-[1200px] sm:max-w-[1200px]',
          'max-h-[calc(100dvh-24px)] overscroll-contain',
          scroll === 'content' ? 'overflow-hidden' : 'overflow-y-auto',
        )}
        {...props}
      >
        {children}
        {showCloseButton && (
          <DialogPrimitive.Close
            data-slot="dialog-dismiss"
            render={<Button variant="ghost" size="icon-sm" />}
          >
            <XIcon />
            <span className="sr-only">Close</span>
          </DialogPrimitive.Close>
        )}
      </DialogPopup>
    </DialogPortal>
  )
}

function DialogHeader({ ...props }: ControlProps<React.ComponentProps<'div'>>) {
  return <div data-slot="dialog-header" className="flex flex-col gap-2" {...props} />
}

function DialogFooter({
  showCloseButton = false,
  leading,
  children,
  ...props
}: ControlProps<React.ComponentProps<'div'>> & {
  showCloseButton?: boolean
  leading?: React.ReactNode
}) {
  return (
    <div
      data-slot="dialog-footer"
      className={cn(
        '-mx-4 -mb-4 flex flex-col-reverse gap-2 rounded-b-xl border-t bg-muted/50 p-4 sm:flex-row sm:justify-end',
      )}
      {...props}
    >
      {leading && <div data-slot="dialog-leading-action">{leading}</div>}
      {children}
      {showCloseButton && (
        <DialogPrimitive.Close render={<Button variant="outline" />}>Close</DialogPrimitive.Close>
      )}
    </div>
  )
}

function DialogTitle({ ...props }: ControlProps<DialogPrimitive.Title.Props>) {
  return (
    <DialogPrimitive.Title
      data-slot="dialog-title"
      className="cn-font-heading text-[1.15rem] leading-none font-medium"
      {...props}
    />
  )
}

function DialogDescription({ ...props }: ControlProps<DialogPrimitive.Description.Props>) {
  return (
    <DialogPrimitive.Description
      data-slot="dialog-description"
      className={cn(
        'text-sm text-muted-foreground *:[a]:underline *:[a]:underline-offset-3 *:[a]:hover:text-foreground',
      )}
      {...props}
    />
  )
}

export {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
}
