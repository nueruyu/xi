import { expect, test } from '@playwright/test'
import { sessionResponse } from './session-response'

test('loads nearby archived answers while reading a search result and scrolling', async ({
  page,
}) => {
  const session = sessionResponse('Reading history')
  const runs = Array.from({ length: 120 }, (_, i) => ({
    id: 'r' + i,
    prompt: i === 0 ? 'Unique destination' : 'Review ' + i,
    status: 'completed',
    follow_ups: [],
    created_at: 'today',
  }))
  const events = runs.map((run, i) => ({
    id: i + 1,
    run_id: run.id,
    kind: 'completed',
    text: i < 70 ? '' : 'Recent',
    text_deferred: i < 70,
    detail: null,
    repository: null,
  }))
  const requested: string[] = []
  const answer = (id: string) => 'Archive ' + id + '\n\n' + 'The earlier notes. '.repeat(200)
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/sessions/s'))
      return route.fulfill({
        json: {
          session,
          runs,
          events: url.searchParams.has('limit_activity') ? events.slice(-50) : events,
        },
      })
    if (url.pathname.endsWith('/activity')) {
      const runIds = url.searchParams.getAll('run_ids')
      return route.fulfill({
        json: {
          events: events.filter((event) => runIds.includes(event.run_id)),
          next_cursor: null,
        },
      })
    }
    const ids = url.searchParams.getAll('ids')
    if (url.pathname.endsWith('/message-characters'))
      return route.fulfill({ json: Object.fromEntries(ids.map((id) => [id, 'acehilnorstv' + id])) })
    if (url.pathname.endsWith('/message-bodies')) {
      requested.push(...ids)
      return route.fulfill({ json: Object.fromEntries(ids.map((id) => [id, answer(id)])) })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('http://localhost:5174/sessions/s')
  await page.getByRole('button', { name: 'Find message' }).click()
  await page.getByRole('searchbox').fill('Unique destination')
  await page.getByRole('button', { name: /Run 1 · You/ }).click()
  await expect(page.locator('#prompt-r0')).toBeFocused()
  await expect(page.locator('#event-1')).toContainText('Archive 1')
  expect(await page.getByRole('article').count()).toBeLessThan(20)
  expect(requested.length).toBeLessThan(15)
  expect(requested).not.toContain('48')
  await page.getByRole('button', { name: 'Show 50 later runs' }).scrollIntoViewIfNeeded()
  await expect(page.locator('#event-48')).toContainText('Archive 48')
  expect(requested.length).toBeLessThan(30)
})
