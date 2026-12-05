import { expect, test } from '@playwright/test'
import { sessionResponse } from './session-response'

test('opens the conversation without a patch request and reuses the reviewed snapshot', async ({
  page,
}) => {
  const session = sessionResponse('Patch review', {
    repositories: ['example/one'],
    created_at: '2026-01-01T00:00:00Z',
  })
  let patchReads = 0
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/patches/42')) {
      patchReads++
      return route.fulfill({
        json: 'diff --git a/demo b/demo\n--- a/demo\n+++ b/demo\n@@ -0,0 +1 @@\n+reviewed line\n',
      })
    }
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('compact')).toBe('true')
      return route.fulfill({
        json: {
          session,
          runs: [],
          events: [
            {
              id: 42,
              run_id: 'r',
              kind: 'diff',
              text: '',
              detail: 'deferred',
              repository: 'example/one',
            },
          ],
        },
      })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await expect(page.getByRole('heading', { name: session.title })).toBeVisible()
  expect(patchReads).toBe(0)
  for (let i = 0; i < 2; i++) {
    await page.getByRole('button', { name: 'Session details', exact: true }).click()
    await expect(page.getByLabel('Diff for demo')).toContainText('+reviewed line')
    await page.getByRole('button', { name: 'Close session details' }).click()
  }
  expect(patchReads).toBe(1)
})

test('loads large tool inputs and outputs on expansion and keeps their summaries', async ({
  page,
}) => {
  const session = sessionResponse('Shell results', { created_at: '2026-01-01T00:00:00Z' })
  const run = {
    id: 'r',
    prompt: 'Run tests',
    status: 'completed',
    follow_ups: [],
    created_at: session.created_at,
  }
  const call = {
    id: 1,
    run_id: 'r',
    kind: 'tool_call',
    text: 'shell',
    tool_call_id: 'c',
    detail: JSON.stringify({ command: 'pytest' }),
    repository: null,
  }
  const result = {
    ...call,
    id: 2,
    kind: 'tool_result',
    detail: '{"exit_code":9}',
    detail_deferred: true,
  }
  const patch = {
    ...call,
    id: 3,
    text: 'apply_patch',
    tool_call_id: 'p',
    detail_deferred: true,
    detail: JSON.stringify({ repository: 'example/demo' }),
  }
  let inputs = 0
  let reads = 0
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return
    if (path.endsWith('/events/3')) {
      inputs++
      return route.fulfill({
        json: {
          ...patch,
          detail_deferred: false,
          detail: JSON.stringify({ repository: 'example/demo', patch: '+edited line' }),
        },
      })
    }
    if (path.endsWith('/events/2')) {
      reads++
      return route.fulfill({
        json: {
          ...result,
          detail_deferred: false,
          detail: JSON.stringify({
            exit_code: 9,
            stdout: 'Before the failure',
            stderr: 'Test failed',
          }),
        },
      })
    }
    if (path.endsWith('/sessions/s'))
      return route.fulfill({ json: { session, runs: [run], events: [call, result, patch] } })
    if (path.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await page.locator('[data-slot="run-activity"] > summary').click()
  const summary = page.locator('[data-activity-kind="tool"] summary').filter({ hasText: 'shell' })
  await expect(summary).toContainText('Exit 9')
  expect(reads).toBe(0)
  for (let i = 0; i < 2; i++) {
    await summary.click()
    await expect(page.getByText('Test failed', { exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Copy stdout' })).toBeAttached()
    await summary.click()
  }
  expect(reads).toBe(1)
  const input = page
    .locator('[data-activity-kind="tool"] summary')
    .filter({ hasText: 'apply_patch' })
  await expect(input).toContainText('example/demo')
  expect(inputs).toBe(0)
  for (let i = 0; i < 2; i++) {
    await input.click()
    await expect(page.getByText(/edited line/)).toBeVisible()
    await input.click()
  }
  expect(inputs).toBe(1)
})

test('loads old answers for a search, retries a missing page and keeps the restored text', async ({
  page,
}) => {
  const session = sessionResponse('Past work')
  const runs = Array.from({ length: 60 }, (_, i) => ({
    id: 'r' + i,
    prompt: 'Instruction ' + i,
    status: 'completed',
    follow_ups: [],
    created_at: 'today',
  }))
  const events = runs.map((run, i) => ({
    id: i + 1,
    run_id: run.id,
    kind: 'completed',
    text: i < 10 ? '' : 'Completed',
    text_deferred: i < 10,
    detail: null,
    repository: null,
  }))
  let reads = 0
  const activityReads: string[][] = []
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('message_window')).toBe('50')
      return route.fulfill({
        json: {
          session,
          runs,
          events: url.searchParams.has('limit_activity') ? events.slice(-50) : events,
        },
      })
    }
    if (url.pathname.endsWith('/activity')) {
      const runIds = url.searchParams.getAll('run_ids')
      activityReads.push(runIds)
      return route.fulfill({
        json: {
          events: events.filter((event) => runIds.includes(event.run_id)),
          next_cursor: null,
        },
      })
    }
    if (url.pathname.endsWith('/message-characters'))
      return route.fulfill({ status: 404, body: '' })
    if (url.pathname.endsWith('/message-bodies')) {
      const ids = url.searchParams.getAll('ids')
      expect(ids).toHaveLength(10)
      if (++reads === 1)
        return route.fulfill({
          status: 503,
          json: { detail: 'History is temporarily unavailable' },
        })
      return route.fulfill({
        json: Object.fromEntries(
          ids.map((id) => [id, id === '1' ? 'Archived **migration** decision' : 'Older answer']),
        ),
      })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await expect(page.getByText('Instruction 59', { exact: true })).toBeVisible()
  expect(activityReads).toEqual([])
  await page.getByRole('button', { name: 'Find message' }).click()
  expect(reads).toBe(0)
  await page.getByRole('searchbox').fill('migration decision')
  await page.getByRole('button', { name: 'Retry history' }).click()
  await page.getByRole('button', { name: /Run 1 · xi/ }).click()
  await expect(page.locator('#event-1')).toBeFocused()
  expect(activityReads).toEqual([runs.slice(0, 10).map((run) => run.id)])
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')))
  await expect(page.locator('#event-1')).toHaveText('Archived migration decision')
  expect(reads).toBe(2)
})

test('a late archive response does not reopen history after jumping to latest', async ({
  page,
}) => {
  const session = sessionResponse('Slow archive')
  const runs = Array.from({ length: 60 }, (_, index) => ({
    id: 'r' + index,
    prompt: 'Instruction ' + index,
    status: 'completed',
    follow_ups: [],
    created_at: session.created_at,
  }))
  let releasePage!: () => void
  const pendingPage = new Promise<void>((resolve) => {
    releasePage = resolve
  })
  let archiveReads = 0
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return
    if (path.endsWith('/sessions/s')) return route.fulfill({ json: { session, runs, events: [] } })
    if (path.endsWith('/activity')) {
      archiveReads++
      await pendingPage
      return route.fulfill({ json: { events: [], next_cursor: null } })
    }
    if (path.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })

  await page.goto('http://localhost:5174/sessions/s')
  const panel = page.getByRole('region', { name: 'Conversation' })
  const latestInstruction = panel.getByText('Instruction 59', { exact: true })
  await expect(latestInstruction).toBeInViewport()
  await panel.evaluate((node) => {
    node.scrollTop = 0
  })
  await expect.poll(() => archiveReads).toBe(1)
  await page.getByRole('button', { name: 'Jump to latest' }).click()
  await expect(latestInstruction).toBeInViewport()

  const archiveResponse = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith('/activity'),
  )
  releasePage()
  await (await archiveResponse).finished()
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  )
  await expect(panel.getByRole('button', { name: 'Show 10 earlier runs' })).toBeAttached()
  await expect(latestInstruction).toBeInViewport()
})

test('opens interrupted tool activity on demand and keeps the same disclosure after retry', async ({
  page,
}) => {
  const session = sessionResponse('Archived tools')
  const runs = [
    { id: 'r0', prompt: 'Inspect', status: 'interrupted', follow_ups: [], created_at: 'today' },
  ]
  const base = { run_id: 'r0', text: 'shell', detail: null, repository: null }
  const call = {
    ...base,
    id: 1,
    kind: 'tool_call',
    tool_call_id: 'first',
    detail: '{"command":"first command"}',
  }
  const reasoning = { ...base, id: 2, kind: 'reasoning', text: 'Inspect the workspace.' }
  const note = { ...base, id: 6, kind: 'text', text: 'Archived observation' }
  const second = { ...call, id: 3, tool_call_id: 'second', detail: '{"command":"second command"}' }
  const results = [call, second].map((item, i) => ({
    ...item,
    kind: i === 0 ? 'tool_result' : 'tool_interrupted',
    id: i + 4,
    detail: '{"exit_code":0,"stdout":"Tool output"}',
  }))
  const marker = {
    ...base,
    id: 5,
    kind: 'tool_history',
    text: '4',
    detail: JSON.stringify({ calls: 2, failed: 0, cancelled: 0, interrupted: 1 }),
  }
  const cursors: number[] = []
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('defer_old_tools')).toBe('true')
      return route.fulfill({ json: { session, runs, events: [reasoning, marker, note] } })
    }
    if (url.pathname.endsWith('/runs/r0/tools')) {
      const cursor = Number(url.searchParams.get('cursor'))
      expect(url.searchParams.get('through')).toBe('5')
      cursors.push(cursor)
      if (cursors.length === 1) return route.fulfill({ status: 503, json: { detail: 'Try again' } })
      return route.fulfill({ json: { events: [call, second, ...results] } })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  const run = page.getByRole('article', { name: 'Run 1', exact: true })
  const activity = run.locator('[data-slot="run-activity"] > summary')
  await expect(activity).toHaveText('Activity · 1 reasoning step · 2 tool calls · 1 interrupted')
  await expect(run.getByText('Archived observation')).toBeVisible()
  expect(cursors).toEqual([])
  await activity.press('Enter')
  await expect(run.getByRole('alert')).toBeVisible()
  await expect(run.locator('.tool-activity')).toHaveCount(0)
  await run.getByRole('button', { name: 'Retry tool activity' }).click()
  const rows = run.locator('[data-activity-kind]')
  await expect(rows).toHaveCount(3)
  await expect(activity).toHaveText('Activity · 1 reasoning step · 2 tool calls · 1 interrupted')
  await expect(rows.nth(0)).toContainText('first command')
  await expect(rows.nth(1)).toContainText('Inspect the workspace.')
  await expect(rows.nth(2)).toContainText('second command')
  await expect(run.getByText('Archived observation')).toBeVisible()
  await activity.press('Enter')
  await expect(rows).toHaveCount(0)
  await activity.press('Enter')
  await expect(run.locator('[data-activity-kind]')).toHaveCount(3)
  expect(cursors).toEqual([0, 0])
})

test('remembers archived search characters and reads only plausible bodies', async ({ page }) => {
  const session = sessionResponse('Archive')
  const runs = Array.from({ length: 110 }, (_, i) => ({
    id: 'r' + i,
    prompt: 'Instruction ' + i,
    status: 'completed',
    follow_ups: [],
    created_at: 'today',
  }))
  const events = runs.map((run, i) => ({
    id: i + 1,
    run_id: run.id,
    kind: 'completed',
    text: i < 20 ? '' : 'Recent work',
    text_deferred: i < 20,
    detail: null,
    repository: null,
  }))
  let inventories = 0
  const bodies: string[][] = []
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
    if (url.pathname.endsWith('/message-characters')) {
      inventories++
      if (inventories === 1)
        return route.fulfill({ status: 503, json: { detail: 'Archive unavailable' } })
      return route.fulfill({
        json: Object.fromEntries(
          url.searchParams.getAll('ids').map((id) => [id, id === '1' ? 'deilmopry' : 'abc']),
        ),
      })
    }
    if (url.pathname.endsWith('/message-bodies')) {
      const ids = url.searchParams.getAll('ids')
      bodies.push(ids)
      return route.fulfill({
        json: Object.fromEntries(ids.map((id) => [id, id === '1' ? 'Re**deploy**' : 'abc'])),
      })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  const find = page.getByRole('button', { name: 'Find message' })
  await find.click()
  const input = page.getByRole('searchbox')
  await input.fill('recent')
  const more = page.getByRole('button', { name: 'Show more matches' })
  await expect(more).toBeVisible()
  expect(inventories).toBe(0)
  await more.click()
  await expect(page.getByRole('button', { name: /Run 55 · xi/ })).toBeVisible()
  expect(inventories).toBe(0)
  await input.fill('quartz')
  await page.getByRole('button', { name: 'Retry history' }).click()
  await expect(page.getByText('No matching messages.')).toBeVisible()
  expect(bodies).toEqual([])
  await page.keyboard.press('Escape')
  await find.click()
  await input.fill('redeploy')
  await expect(page.getByRole('button', { name: /Run 1 · xi/ })).toBeVisible()
  expect(inventories).toBe(2)
  expect(bodies).toEqual([['1']])
})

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

test('restores an archived follow-up for search and retains its full Markdown on refresh', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const session = sessionResponse('Old instructions')
  const runs = Array.from({ length: 60 }, (_, i) => ({
    id: 'r' + i,
    prompt: 'Task ' + i,
    status: 'completed',
    created_at: 'today',
    follow_ups: i ? [] : [{ id: 'f', prompt: 'Preview', prompt_ref: 'f', delivered: true }],
  }))
  const events = [
    { id: 7, run_id: 'r0', kind: 'follow_up_accepted', text: '', detail: 'f', repository: null },
  ]
  const full = 'Review **archived** [decision](https://example.org)'
  let snapshots = 0,
    bodies = 0
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('defer_old_instructions')).toBe('true')
      snapshots++
      return route.fulfill({
        json: { session, runs, events: url.searchParams.has('limit_activity') ? [] : events },
      })
    }
    if (url.pathname.endsWith('/activity')) {
      const runIds = url.searchParams.getAll('run_ids')
      return route.fulfill({
        json: {
          events: events.filter((event) => runIds.includes(event.run_id)),
          next_cursor: null,
        },
      })
    }
    if (url.pathname.endsWith('/instruction-text')) {
      const request = route.request().postDataJSON()
      expect(request.ids).toEqual(['f'])
      if (request.characters_only) {
        expect(request.bucketed).toBe(true)
        return route.fulfill({ json: { f: 'acdeghilmnoprstvwx' } })
      }
      bodies++
      return route.fulfill({ json: { f: full } })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await page.getByRole('button', { name: 'Find message' }).click()
  await page.getByRole('searchbox').fill('archived decision')
  await page.getByRole('button', { name: /Run 1 · You/ }).click()
  await expect(page.locator('#event-7')).toBeFocused()
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')))
  await expect.poll(() => snapshots).toBeGreaterThan(1)
  await page.getByRole('button', { name: 'Copy follow-up' }).click()
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(full)
  expect(bodies).toBe(1)
})
