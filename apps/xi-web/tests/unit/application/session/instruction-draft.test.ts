import { expect, it } from 'vitest'
import { afterDelivery, deliveryTarget } from '@/application/session/instruction-draft'

const draft = { text: 'Continue', submissionId: 'one' }

it('retries the original queue or follow-up even if a different run is current', () => {
  expect(deliveryTarget(draft, 'next')).toBe('next')
  expect(deliveryTarget({ ...draft, attemptedRun: null }, 'next')).toBeNull()
  expect(deliveryTarget({ ...draft, attemptedRun: 'previous' }, 'next')).toBe('previous')
})

it('settles only the submitted draft and lets a rejected draft choose a new run', () => {
  const attempted = { ...draft, attemptedRun: 'previous' }
  expect(afterDelivery(attempted, 'obsolete', 'delivered')).toBe(attempted)
  expect(afterDelivery(attempted, 'one', 'delivered')).toBeNull()
  const rejected = afterDelivery(attempted, 'one', 'rejected')
  expect(rejected).toEqual({ ...draft, attemptedRun: undefined })
  expect(deliveryTarget(rejected!, 'next')).toBe('next')
})
