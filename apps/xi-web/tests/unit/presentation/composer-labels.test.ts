import { expect, it } from 'vitest'
import { composerLabels } from '@/presentation/sessions/composer-labels'

const idle = {
  active: false,
  waiting: false,
  canAddToCurrent: false,
  retrying: false,
  retryIsFollowUp: false,
}

it('describes the action for each shortcut, including when button and shortcut have different targets', () => {
  expect(composerLabels(idle)).toMatchObject({ shortcut: 'Send', submitLabel: 'Send instruction' })
  const active = { ...idle, active: true }
  expect(composerLabels(active)).toMatchObject({ shortcut: 'Queue', submitLabel: 'Queue next run' })
  const live = { ...active, canAddToCurrent: true }
  expect(composerLabels(live)).toMatchObject({
    shortcut: 'Add to current run',
    submitLabel: 'Queue next run',
  })
  expect(composerLabels({ ...live, waiting: true }).hint).toContain('paused for approval')
  const retry = { ...active, retrying: true }
  expect(composerLabels(retry)).toMatchObject({
    shortcut: 'Retry delivery',
    hint: 'Retry uses the original queued instruction.',
  })
  expect(composerLabels({ ...retry, retryIsFollowUp: true }).hint).toContain('original follow-up')
})
