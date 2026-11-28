import { composerLabels } from './composer-labels'
import type { RefObject } from 'react'
import { instructionLimit } from '@/domain/run'
import type { useInstructionComposer } from '@/application/run'
import { isComposing } from 'coding-agent-ui/text'
import { Button } from 'coding-agent-ui'

export function SessionComposer({
  composer,
  input,
  active,
  waiting,
}: {
  composer: ReturnType<typeof useInstructionComposer>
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
    deleting,
    overLimit,
    retryIsFollowUp,
    error,
  } = composer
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
          submit(false)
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
            <kbd>Ctrl ↵</kbd> {shortcut}
          </span>
          <div className="composer-actions">
            <Button
              size="sm"
              variant={canAddToCurrent ? 'outline' : 'default'}
              type="submit"
              disabled={!canSend}
            >
              {sending ? 'Sending…' : submitLabel}
            </Button>
            {canAddToCurrent && (
              <Button size="sm" type="button" disabled={!canSend} onClick={() => submit(true)}>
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
