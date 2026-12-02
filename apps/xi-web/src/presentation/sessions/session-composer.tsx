import { composerLabels } from './composer-labels'
import type { RefObject } from 'react'
import { instructionLimit } from '@/domain/run'
import { useInstructionComposer } from '@/application/run'
import { isComposing } from 'coding-agent-ui/text'
import { Button } from 'coding-agent-ui'

export function SessionComposer({
  sessionId,
  currentRunId,
  stopping,
  deleting,
  onSent,
  input,
  active,
  waiting,
}: {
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

  return (
    <>
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          submit(canAddToCurrent)
        }}
      >
        <textarea
          ref={input}
          aria-label="Instruction"
          placeholder="Give xi an instruction…"
          aria-describedby="composer-hint"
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
        <div className="composer-tools">
          <span className="send-shortcut">
            <kbd>{/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'} ↵</kbd> {shortcut}
          </span>
          <div className="composer-actions">
            <Button
              size="sm"
              variant={canAddToCurrent ? 'outline' : 'default'}
              type={canAddToCurrent ? 'button' : 'submit'}
              onClick={canAddToCurrent ? () => submit(false) : undefined}
              disabled={!canSend}
            >
              {sending ? 'Sending…' : submitLabel}
            </Button>
            {canAddToCurrent && (
              <Button size="sm" type="submit" disabled={!canSend}>
                Add to current run
              </Button>
            )}
          </div>
        </div>
        {overLimit && (
          <p role="alert">
            Instructions can contain up to {instructionLimit.toLocaleString('en-US')} characters.
            Your text has been kept.
          </p>
        )}
        {error && <p role="alert">{error}</p>}
      </form>
      <p className="composer-hint" id="composer-hint">
        {hint}
      </p>
    </>
  )
}
