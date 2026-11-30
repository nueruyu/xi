import { Check, Copy } from 'lucide-react'
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { Button } from './button.js'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from './dialog.js'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from './tooltip.js'

const ManualCopy = createContext<(text: string, trigger: HTMLButtonElement) => void>(() => {})

export function CopyProvider({ children }: { children: ReactNode }) {
  const [source, setSource] = useState<string | null>(null)
  const field = useRef<HTMLTextAreaElement>(null)
  const returnTo = useRef<HTMLButtonElement>(null)
  const open = useCallback((value: string, trigger: HTMLButtonElement) => {
    returnTo.current = trigger
    setSource(value)
  }, [])
  return (
    <ManualCopy.Provider value={open}>
      <TooltipProvider delay={350}>
        {children}
        <Dialog
          open={source !== null}
          onOpenChange={(next) => {
            if (!next) setSource(null)
          }}
        >
          <DialogContent
            className="copy-fallback-dialog"
            initialFocus={field}
            finalFocus={returnTo}
          >
            <DialogTitle>Copy manually</DialogTitle>
            <DialogDescription>
              The browser could not write to the clipboard. Copy the selected text using your
              device’s copy command.
            </DialogDescription>
            <textarea
              className="copy-source"
              aria-label="Text to copy"
              ref={field}
              readOnly
              value={source ?? ''}
              onFocus={(e) => e.currentTarget.select()}
            />
          </DialogContent>
        </Dialog>
      </TooltipProvider>
    </ManualCopy.Provider>
  )
}

export function CopyButton({
  label,
  text,
  className = '',
  showLabel = false,
}: {
  label: string
  text: string
  className?: string
  showLabel?: boolean
}) {
  const manual = useContext(ManualCopy)
  const [copied, setCopied] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <Button
            type="button"
            size={showLabel ? 'default' : 'icon-xs'}
            variant={showLabel ? 'outline' : 'ghost'}
            className={'copy-action ' + className}
            aria-label={label}
            onClick={async (event) => {
              const trigger = event.currentTarget
              try {
                await navigator.clipboard.writeText(text)
                if (!trigger.isConnected) return
                setCopied(true)
                window.clearTimeout(timer.current)
                timer.current = window.setTimeout(() => setCopied(false), 1600)
              } catch {
                if (trigger.isConnected) manual(text, trigger)
              }
            }}
          />
        }
      >
        {copied ? <Check size={14} /> : <Copy size={14} />}
        {showLabel && label}
        <span className="sr-only" role="status">
          {copied ? 'Copied' : ''}
        </span>
      </TooltipTrigger>
      <TooltipContent>{copied ? 'Copied' : label}</TooltipContent>
    </Tooltip>
  )
}
