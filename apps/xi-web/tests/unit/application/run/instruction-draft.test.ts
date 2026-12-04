import { expect, it } from 'vitest'
import { applyDeliveryOutcome, resolveDeliveryTarget } from '@/application/run/instruction-draft'

const draft = { text: 'Continue', submissionId: 'one' }

it('retries the original queue or follow-up even if a different run is current', () => {
  expect(resolveDeliveryTarget(draft, 'next')).toBe('next')
  expect(resolveDeliveryTarget({ ...draft, attemptedRun: null }, 'next')).toBeNull()
  expect(resolveDeliveryTarget({ ...draft, attemptedRun: 'previous' }, 'next')).toBe('previous')
})

it('settles only the submitted draft and lets a rejected draft choose a new run', () => {
  const attempted = { ...draft, attemptedRun: 'previous' }
  expect(applyDeliveryOutcome(attempted, 'obsolete', 'delivered')).toBe(attempted)
  expect(applyDeliveryOutcome(attempted, 'one', 'delivered')).toBeNull()
  const rejected = applyDeliveryOutcome(attempted, 'one', 'rejected')
  expect(rejected).toEqual({ ...draft, attemptedRun: undefined })
  expect(resolveDeliveryTarget(rejected!, 'next')).toBe('next')
})
