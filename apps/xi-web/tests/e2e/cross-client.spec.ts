import { expect, test } from '@playwright/test'

test('updates the title and removes an externally revoked grant in an idle session', async ({ page }) => {
  const session = { id: 's', environment_id: 'e', environment_name: 'Lab', repositories: ['example/one'],
    title: 'Initial title', created_at: '2026-01-01T00:00:00Z', deleting: false }
  let title = session.title
  let grant = true
  let detailReads = 0
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return // The idle stream emits no activity during this test.
    if (path.endsWith('/publication-approvals')) {
      await route.fulfill({ json: { pending: [], grants: grant ? [{ action: 'push', repository: 'example/one', branch: 'xi/work' }] : [] } })
    } else if (path === '/api/sessions/s') {
      detailReads++
      await route.fulfill({ json: { session, runs: [], events: [] } })
    } else if (path === '/api/sessions') {
      await route.fulfill({ json: { sessions: [{ ...session, title, work_state: null, queued_runs: 0 }] } })
    } else {
      await route.fulfill({ json: { environments: [] } })
    }
  })
  await page.goto('http://localhost:5174/sessions/s')
  await expect(page.getByRole('heading', { name: 'Initial title' })).toBeVisible()
  const grants = page.getByText('Session publishing permissions (1)', { exact: true })
  await expect(grants).toBeVisible()
  const composer = page.getByRole('textbox', { name: 'Instruction' })
  await composer.fill('Local draft')
  const readsBeforeChange = detailReads
  title = 'Renamed in terminal'
  grant = false
  await expect(page.getByRole('heading', { name: title })).toBeVisible({ timeout: 8000 })
  await expect(grants).toBeHidden({ timeout: 8000 })
  await expect(composer).toHaveValue('Local draft')
  expect(detailReads).toBe(readsBeforeChange)
})

test('opens the conversation without a patch request and reuses the reviewed snapshot', async ({ page }) => {
  const session = { id: 's', environment_id: 'e', environment_name: 'Lab', repositories: ['example/one'],
    title: 'Patch review', created_at: '2026-01-01T00:00:00Z', deleting: false }
  let patchReads = 0
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/patches/42')) {
      patchReads++
      return route.fulfill({ json: 'diff --git a/demo b/demo\n--- a/demo\n+++ b/demo\n@@ -0,0 +1 @@\n+reviewed line\n' })
    }
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('compact')).toBe('true')
      return route.fulfill({ json: { session, runs: [], events: [{ id: 42, run_id: 'r', kind: 'diff',
        text: '', detail: 'deferred', repository: 'example/one' }] } })
    }
    if (url.pathname.endsWith('/publication-approvals')) return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await expect(page.getByRole('heading', { name: session.title })).toBeVisible()
  expect(patchReads).toBe(0)
  for (let i = 0; i < 2; i++) {
    await page.getByRole('tab', { name: 'Changes' }).click()
    await expect(page.getByLabel('Diff for demo')).toContainText('+reviewed line')
    await page.getByRole('tab', { name: 'Conversation' }).click()
  }
  expect(patchReads).toBe(1)
})

test('reconnects a silent stream from its cursor after the API recovers an interrupted run', async ({ page }) => {
  const session = { id: 's', environment_id: 'e', environment_name: 'Lab', repositories: [],
    title: 'Recover work', created_at: '2026-01-01T00:00:00Z', deleting: false }
  let restarted = false
  let detailReads = 0
  const cursors: string[] = []
  const run = { id: 'r', prompt: 'Repair the parser', follow_ups: [], created_at: session.created_at }
  const event = { id: 1, kind: 'started', run_id: 'r', text: 'Started', repository: null, detail: null }
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) {
      cursors.push(url.searchParams.get('cursor') ?? '')
      if (!restarted) return
      return route.fulfill({ contentType: 'text/event-stream', body: 'id: 2\nevent: activity\ndata: ' +
        JSON.stringify({ ...event, id: 2, kind: 'interrupted', text: 'Stopped during restart' }) + '\n\n' })
    }
    if (url.pathname.endsWith('/publication-approvals')) return route.fulfill({ json: { pending: [], grants: [] } })
    if (url.pathname.endsWith('/runs')) return route.fulfill({ json: { runs: [{ ...run, status: 'interrupted' }] } })
    if (url.pathname.endsWith('/sessions/s')) {
      detailReads++
      return route.fulfill({ json: { session, runs: [{ ...run, status: 'running' }], events: [event] } })
    }
    return route.fulfill({ json: { sessions: [{ ...session, last_event_id: restarted ? 2 : 1,
      work_state: restarted ? null : 'running', queued_runs: 0 }], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await expect(page.getByRole('button', { name: 'Stop run' })).toBeVisible()
  const composer = page.getByRole('textbox', { name: 'Instruction' })
  await composer.fill('Continue')
  await expect.poll(() => cursors.length).toBe(1)
  restarted = true
  await expect(page.getByText('Stopped during restart')).toBeVisible({ timeout: 10000 })
  await expect(page.getByRole('button', { name: 'Stop run' })).toBeHidden()
  await expect(composer).toHaveValue('Continue')
  expect(cursors.slice(0, 2)).toEqual(['1', '1'])
  expect(detailReads).toBe(1)
})

test('loads large tool output on expansion and preserves its collapsed exit status', async ({ page }) => {
  const session = { id: 's', environment_id: 'e', environment_name: 'Lab', repositories: [],
    title: 'Shell results', created_at: '2026-01-01T00:00:00Z', deleting: false }
  const run = { id: 'r', prompt: 'Run tests', status: 'completed', follow_ups: [], created_at: session.created_at }
  const call = { id: 1, run_id: 'r', kind: 'tool_call', text: 'shell', tool_call_id: 'c',
    detail: JSON.stringify({ command: 'pytest' }), repository: null }
  const result = { ...call, id: 2, kind: 'tool_result', detail: '{"exit_code":9}', detail_deferred: true }
  let reads = 0
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return
    if (path.endsWith('/events/2')) {
      reads++
      return route.fulfill({ json: { ...result, detail_deferred: false,
        detail: JSON.stringify({ exit_code: 9, stdout: 'Before the failure', stderr: 'Test failed' }) } })
    }
    if (path.endsWith('/sessions/s')) return route.fulfill({ json: { session, runs: [run], events: [call, result] } })
    if (path.endsWith('/publication-approvals')) return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  const summary = page.locator('.tool-step summary')
  await expect(summary).toContainText('Exit 9')
  expect(reads).toBe(0)
  for (let i = 0; i < 2; i++) {
    await summary.click()
    await expect(page.getByText('Test failed', { exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Copy stdout' })).toBeAttached()
    await summary.click()
  }
  expect(reads).toBe(1)
})
