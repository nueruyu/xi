import { expect, it } from 'vitest'
import { matchingSessions } from '@/application/session'
import { session } from '../../../session-fixtures'

it('requires every term across title, environment and repositories, ignoring case and extra spaces', () => {
  const base = { ...session, queuedRuns: 0, workState: null }
  const sessions = [
    { ...base, title: 'Fix parser' },
    { ...base, title: 'Update docs' },
    { ...base, title: 'Fix parser', repositories: ['example/util'] },
  ]
  expect(matchingSessions(sessions, '  PARSER  example/XI tools ')).toEqual([sessions[0]])
  expect(matchingSessions(sessions, '   ')).toEqual(sessions)
})
