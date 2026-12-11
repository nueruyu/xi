import { expect, it } from 'vitest'
import { resolveDeliveryTarget } from '@/application/run/instruction-draft'

const draft = { text: 'Continue', submissionId: 'one' }

it('retries the original queue or follow-up even if a different run is current', () => {
  expect(resolveDeliveryTarget(draft, 'next')).toBe('next')
  expect(resolveDeliveryTarget({ ...draft, attemptedRun: null }, 'next')).toBeNull()
  expect(resolveDeliveryTarget({ ...draft, attemptedRun: 'previous' }, 'next')).toBe('previous')
})
