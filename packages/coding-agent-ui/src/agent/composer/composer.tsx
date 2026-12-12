import { ArrowUp, Layers2, Square } from 'lucide-react'
import type { ReactNode, Ref } from 'react'
import { Button } from '../../ui/controls/index.js'
import { Textarea } from '../../ui/controls/index.js'
import { Row } from '../../ui/layout/index.js'
import { Notice } from '../../ui/content/index.js'
import { StatusIndicator } from '../../ui/content/index.js'
import { isComposing } from '../../ui/text/index.js'

export function Composer({
  value,
  onChange,
  onSubmit,
  onFollowUp,
  submitLabel,
  buttonLabel,
  shortcut,
  hint,
  input,
  disabled,
  invalid,
  canSubmit,
  iconOnly,
  context,
  options,
  error,
  validationMessage,
  placeholder,
}: {
  value: string
  onChange: (text: string) => void
  onSubmit: () => void
  onFollowUp?: () => void
  submitLabel: string
  buttonLabel: string
  shortcut: string
  hint?: string
  input?: Ref<HTMLTextAreaElement>
  disabled?: boolean
  invalid?: boolean
  canSubmit: boolean
  iconOnly?: boolean
  context?: ReactNode
  options?: ReactNode
  error?: string
  validationMessage?: string
  placeholder: string
}) {
  const submitDefault = onFollowUp ?? onSubmit
  return (
    <>
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          if (canSubmit) submitDefault()
        }}
      >
        <Textarea
          variant="plain"
          ref={input}
          aria-label="Instruction"
          placeholder={placeholder}
          aria-describedby={hint ? 'composer-hint' : undefined}
          aria-invalid={invalid || undefined}
          rows={3}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          disabled={disabled}
          onKeyDown={(event) => {
            if (
              event.key !== 'Enter' ||
              !(event.ctrlKey || event.metaKey) ||
              event.shiftKey ||
              event.altKey ||
              isComposing(event.nativeEvent)
            )
              return
            event.preventDefault()
            if (canSubmit && !event.repeat) submitDefault()
          }}
        />
        <Row justify="between" data-slot="composer-tools">
          {context}
          <Row wrap gap="xs" data-slot="composer-actions">
            {options}
            <span className="send-shortcut" title={shortcut}>
              <kbd>{/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'} ↵</kbd>
            </span>
            <Button
              size="sm"
              variant={onFollowUp ? 'outline' : 'default'}
              data-action={iconOnly ? 'send' : undefined}
              aria-label={buttonLabel}
              title={submitLabel}
              type={onFollowUp ? 'button' : 'submit'}
              onClick={onFollowUp ? onSubmit : undefined}
              disabled={!canSubmit}
            >
              {iconOnly ? <ArrowUp size={18} /> : buttonLabel}
            </Button>
            {onFollowUp && (
              <Button size="sm" type="submit" disabled={!canSubmit}>
                Add to current run
              </Button>
            )}
          </Row>
        </Row>
        {validationMessage && <Notice tone="error">{validationMessage}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
      </form>
      {hint && (
        <p className="composer-hint" id="composer-hint">
          {hint}
        </p>
      )}
    </>
  )
}

export function ComposerContext({
  title,
  items,
  itemLabel,
}: {
  title: string
  items: readonly string[]
  itemLabel: string
}) {
  return (
    <details className="session-context">
      <summary>
        <Layers2 size={14} /> <span className="context-name">{title}</span>
        <span className="context-count">
          {items.length} {itemLabel}
        </span>
      </summary>
      <div>
        <strong>{title}</strong>
        {items.map((item) => (
          <code key={item}>{item}</code>
        ))}
      </div>
    </details>
  )
}

export function RunControls({
  label,
  waiting,
  queuedCount,
  onStop,
  stopping,
}: {
  label: string
  waiting?: boolean
  queuedCount?: number
  onStop?: () => void
  stopping?: boolean
}) {
  return (
    <Row data-slot="run-controls">
      {!!queuedCount && <span className="queued-count">{queuedCount} queued</span>}
      <StatusIndicator data-slot="run-flag" role="status" tone={waiting ? 'warning' : 'active'}>
        {label}
      </StatusIndicator>
      {onStop && (
        <Button type="button" variant="outline" size="sm" disabled={stopping} onClick={onStop}>
          <Square size={13} /> Stop run
        </Button>
      )}
    </Row>
  )
}
