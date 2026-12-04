import { composerLabels } from './composer-labels'
import { ArrowUp } from 'lucide-react'
import type { ReactNode, RefObject } from 'react'
import { instructionLimit } from '@/domain/run'
import { useInstructionComposer } from '@/application/run'
import { isComposing } from 'coding-agent-ui/text'
import { Button, Textarea, Notice, Row } from 'coding-agent-ui'

export function SessionComposer({
  sessionId,
  context,
  currentRunId,
  stopping,
  deleting,
  onSent,
  input,
  active,
  waiting,
}: {
  context: ReactNode
  sessionId: string
  currentRunId?: string
  stopping: boolean
  deleting: boolean
  onSent: () => void
  input: RefObject<HTMLTextAreaElement | null>
  active: boolean
  waiting: boolean
}) {
  const {
    text,
    setText,
    submit,
    canSend,
    canAddToCurrent,
    sending,
    retrying,
    overLimit,
    retryIsFollowUp,
    error,
  } = useInstructionComposer(
    sessionId,
    currentRunId ? { id: currentRunId } : undefined,
    stopping,
    deleting,
    onSent,
  )
  const { shortcut, submitLabel, hint } = composerLabels({
    retrying,
    retryIsFollowUp,
    canAddToCurrent,
    active,
    waiting,
  })

  const iconOnly = !canAddToCurrent && !active && !retrying && !sending
  const buttonLabel = sending ? 'Sending…' : submitLabel

  return (
    <>
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          submit(canAddToCurrent)
        }}
      >
        <Textarea
          variant="plain"
          ref={input}
          aria-label="Instruction"
          placeholder="Give xi an instruction…"
          aria-describedby={hint ? 'composer-hint' : undefined}
          aria-invalid={overLimit || undefined}
          rows={3}
          value={text}
          onChange={(event) => setText(event.target.value)}
          disabled={deleting}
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
            if (!event.repeat) submit(canAddToCurrent)
          }}
        />
        <Row justify="between" className="composer-tools">
          {context}
          <Row wrap gap="xs" className="composer-actions">
            <span className="send-shortcut" title={shortcut}>
              <kbd>{/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'} ↵</kbd>
            </span>
            <Button
              size="sm"
              variant={canAddToCurrent ? 'outline' : 'default'}
              className={iconOnly ? 'send-icon' : undefined}
              aria-label={buttonLabel}
              title={submitLabel}
              type={canAddToCurrent ? 'button' : 'submit'}
              onClick={canAddToCurrent ? () => submit(false) : undefined}
              disabled={!canSend}
            >
              {iconOnly ? <ArrowUp size={18} /> : buttonLabel}
            </Button>
            {canAddToCurrent && (
              <Button size="sm" type="submit" disabled={!canSend}>
                Add to current run
              </Button>
            )}
          </Row>
        </Row>
        {overLimit && (
          <Notice tone="error">
            Instructions can contain up to {instructionLimit.toLocaleString('en-US')} characters.
            Your text has been kept.
          </Notice>
        )}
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
