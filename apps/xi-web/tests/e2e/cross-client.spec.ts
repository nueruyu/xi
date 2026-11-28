import { expect, test } from '@playwright/test'

test('updates the title and removes an externally revoked grant in an idle session', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: ['example/one'],
    title: 'Initial title',
    created_at: '2026-01-01T00:00:00Z',
    deleting: false,
  }
  let title = session.title
  let grant = true
  let detailReads = 0
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return // The idle stream emits no activity during this test.
    if (path.endsWith('/publication-approvals')) {
      await route.fulfill({
        json: {
          pending: [],
          grants: grant ? [{ action: 'push', repository: 'example/one', branch: 'xi/work' }] : [],
        },
      })
    } else if (path === '/api/sessions/s') {
      detailReads++
      await route.fulfill({ json: { session, runs: [], events: [] } })
    } else if (path === '/api/sessions') {
      await route.fulfill({
        json: { sessions: [{ ...session, title, work_state: null, queued_runs: 0 }] },
      })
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

test('opens the conversation without a patch request and reuses the reviewed snapshot', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: ['example/one'],
    title: 'Patch review',
    created_at: '2026-01-01T00:00:00Z',
    deleting: false,
  }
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
    await page.getByRole('tab', { name: 'Changes' }).click()
    await expect(page.getByLabel('Diff for demo')).toContainText('+reviewed line')
    await page.getByRole('tab', { name: 'Conversation' }).click()
  }
  expect(patchReads).toBe(1)
})

test('reconnects a silent stream from its cursor after the API recovers an interrupted run', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Recover work',
    created_at: '2026-01-01T00:00:00Z',
    deleting: false,
  }
  let restarted = false
  let detailReads = 0
  const cursors: string[] = []
  const run = {
    id: 'r',
    prompt: 'Repair the parser',
    follow_ups: [],
    created_at: session.created_at,
  }
  const event = {
    id: 1,
    kind: 'started',
    run_id: 'r',
    text: 'Started',
    repository: null,
    detail: null,
  }
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) {
      cursors.push(url.searchParams.get('cursor') ?? '')
      if (!restarted) return
      return route.fulfill({
        contentType: 'text/event-stream',
        body:
          'id: 2\nevent: activity\ndata: ' +
          JSON.stringify({ ...event, id: 2, kind: 'interrupted', text: 'Stopped during restart' }) +
          '\n\n',
      })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    if (url.pathname.endsWith('/runs'))
      return route.fulfill({ json: { runs: [{ ...run, status: 'interrupted' }] } })
    if (url.pathname.endsWith('/sessions/s')) {
      detailReads++
      return route.fulfill({
        json: { session, runs: [{ ...run, status: 'running' }], events: [event] },
      })
    }
    return route.fulfill({
      json: {
        sessions: [
          {
            ...session,
            last_event_id: restarted ? 2 : 1,
            work_state: restarted ? null : 'running',
            queued_runs: 0,
          },
        ],
        environments: [],
      },
    })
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

test('loads large tool inputs and outputs on expansion and keeps their summaries', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Shell results',
    created_at: '2026-01-01T00:00:00Z',
    deleting: false,
  }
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
  const summary = page.locator('.tool-step summary').filter({ hasText: 'shell' })
  await expect(summary).toContainText('Exit 9')
  expect(reads).toBe(0)
  for (let i = 0; i < 2; i++) {
    await summary.click()
    await expect(page.getByText('Test failed', { exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Copy stdout' })).toBeAttached()
    await summary.click()
  }
  expect(reads).toBe(1)
  const input = page.locator('.tool-step summary').filter({ hasText: 'apply_patch' })
  await expect(input).toContainText('example/demo')
  expect(inputs).toBe(0)
  for (let i = 0; i < 2; i++) {
    await input.click()
    await expect(page.getByText(/edited line/)).toBeVisible()
    await input.click()
  }
  expect(inputs).toBe(1)
})

test('catches up from the last cursor while streaming is unavailable', async ({ page }) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Offline stream',
    created_at: '2026-01-01T00:00:00Z',
    deleting: false,
  }
  const run = { id: 'r', prompt: 'Work', follow_ups: [], created_at: session.created_at }
  const initial = {
    id: 1,
    run_id: 'r',
    kind: 'started',
    text: 'Started',
    repository: null,
    detail: null,
  }
  const missed = Array.from({ length: 101 }, (_, i) => ({
    ...initial,
    id: i + 2,
    kind: i === 100 ? 'completed' : 'text',
    text: i === 100 ? 'Finished offline' : 'Update ' + i,
  }))
  let changed = false
  let details = 0
  const pages: number[] = []
  const streamStarts: number[] = []
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) {
      streamStarts.push(Number(url.searchParams.get('cursor')))
      return route.fulfill({ status: 503, body: 'SSE is unavailable' })
    }
    if (url.pathname.endsWith('/activity')) {
      const cursor = Number(url.searchParams.get('cursor'))
      pages.push(cursor)
      return route.fulfill({ json: { events: missed.filter((e) => e.id > cursor).slice(0, 100) } })
    }
    if (url.pathname.endsWith('/runs'))
      return route.fulfill({ json: { runs: [{ ...run, status: 'completed' }] } })
    if (url.pathname.endsWith('/sessions/s')) {
      details++
      return route.fulfill({
        json: { session, runs: [{ ...run, status: 'running' }], events: [initial] },
      })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({
      json: {
        sessions: [
          {
            ...session,
            last_event_id: changed ? 102 : 1,
            work_state: changed ? null : 'running',
            queued_runs: 0,
          },
        ],
        environments: [],
      },
    })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await expect(page.getByText('Live updates disconnected.', { exact: false })).toBeVisible()
  await expect.poll(() => streamStarts.length, { timeout: 7000 }).toBeGreaterThan(1)
  expect(details).toBe(1)
  expect(pages).toEqual([])
  changed = true
  await expect(page.getByText('Finished offline', { exact: true })).toBeVisible({ timeout: 9000 })
  await expect(page.getByRole('button', { name: 'Stop run' })).toBeHidden()
  await expect.poll(() => streamStarts).toContain(102)
  expect(details).toBe(1)
  expect(pages).toEqual([1, 101])
})

test('keeps a cancellation observed while a previous snapshot is still downloading', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Delayed snapshot',
    created_at: '2026-01-01T00:00:00Z',
    deleting: false,
  }
  const run = { id: 'r', prompt: 'Review parser', follow_ups: [], created_at: session.created_at }
  const earlier = { ...run, id: 'earlier', prompt: 'Previous instruction', status: 'completed' }
  const queued = {
    id: 1,
    run_id: 'r',
    kind: 'queued',
    text: 'Queued',
    repository: null,
    detail: null,
  }
  let reads = 0,
    cancelled = false
  let finishSnapshot!: () => void, publish!: () => void
  const held = new Promise<void>((resolve) => {
    finishSnapshot = resolve
  })
  const activity = new Promise<void>((resolve) => {
    publish = resolve
  })
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) {
      await activity
      return route.fulfill({
        contentType: 'text/event-stream',
        body:
          'id: 2\nevent: activity\ndata: ' +
          JSON.stringify({
            ...queued,
            id: 2,
            kind: 'cancelled',
            text: 'Cancelled in the terminal',
          }) +
          '\n\n',
      })
    }
    if (path.endsWith('/runs')) {
      expect(new URL(route.request().url()).searchParams.get('after')).toBe('1')
      return route.fulfill({ json: { partial: true, runs: [{ ...run, status: 'cancelled' }] } })
    }
    if (path.endsWith('/sessions/s')) {
      reads++
      if (reads === 2) await held
      return route.fulfill({
        json: { session, runs: [earlier, { ...run, status: 'queued' }], events: [queued] },
      })
    }
    if (path.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({
      json: {
        sessions: [
          {
            ...session,
            last_event_id: cancelled ? 2 : 1,
            work_state: cancelled ? null : 'queued',
            queued_runs: cancelled ? 0 : 1,
          },
        ],
        environments: [],
      },
    })
  })
  await page.goto('http://localhost:5174/sessions/s')
  const cancel = page.getByRole('button', { name: 'Cancel queued run' })
  await expect(cancel).toBeVisible()
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')))
  await expect.poll(() => reads).toBe(2)
  const delayed = page.waitForResponse(
    (response) => new URL(response.url()).pathname === '/api/sessions/s',
  )
  try {
    cancelled = true
    publish()
    await expect(cancel).toBeHidden()
  } finally {
    finishSnapshot()
  }
  await (await delayed).finished()
  await page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  )
  await expect(page.getByText('Cancelled in the terminal')).toBeVisible()
  await expect(page.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(cancel).toHaveCount(0)
  await expect(page.getByText('Previous instruction', { exact: true })).toBeVisible()
})

test('loads old answers for a search, retries a missing page and keeps the restored text', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Past work',
    created_at: 'today',
    deleting: false,
  }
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
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('message_window')).toBe('50')
      return route.fulfill({ json: { session, runs, events } })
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
  await page.getByRole('button', { name: 'Find message' }).click()
  expect(reads).toBe(0)
  await page.getByRole('searchbox').fill('migration decision')
  await page.getByRole('button', { name: 'Retry history' }).click()
  await page.getByRole('button', { name: /Run 1 · xi/ }).click()
  await expect(page.locator('#event-1')).toBeFocused()
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')))
  await expect(page.locator('#event-1')).toHaveText('Archived migration decision')
  expect(reads).toBe(2)
})

test('opens archived tool activity on demand, retries a failed page and reuses the complete transcript', async ({
  page,
}) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Archived tools',
    created_at: 'today',
    deleting: false,
  }
  const runs = Array.from({ length: 54 }, (_, i) => ({
    id: 'r' + i,
    prompt: 'Instruction ' + i,
    status: 'completed',
    follow_ups: [],
    created_at: 'today',
  }))
  const base = { run_id: 'r0', text: 'shell', detail: null, repository: null }
  const call = {
    ...base,
    id: 1,
    kind: 'tool_call',
    tool_call_id: 'first',
    detail: '{"command":"first command"}',
  }
  const note = { ...base, id: 2, kind: 'text', text: 'Archived observation' }
  const second = { ...call, id: 3, tool_call_id: 'second', detail: '{"command":"second command"}' }
  const results = [call, second].map((item, i) => ({
    ...item,
    kind: 'tool_result',
    id: i + 4,
    detail: '{"exit_code":0,"stdout":"Tool output"}',
  }))
  const marker = { ...base, id: 5, kind: 'tool_history', text: '4' }
  const cursors: number[] = []
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('defer_old_tools')).toBe('true')
      return route.fulfill({ json: { session, runs, events: [note, marker] } })
    }
    if (url.pathname.endsWith('/runs/r0/tools')) {
      const cursor = Number(url.searchParams.get('cursor'))
      expect(url.searchParams.get('through')).toBe('5')
      cursors.push(cursor)
      if (cursors.length === 2) return route.fulfill({ status: 503, json: { detail: 'Try again' } })
      return route.fulfill({ json: { events: cursor ? results : [call, second] } })
    }
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  await page.getByRole('button', { name: 'Find message' }).click()
  await page.getByRole('searchbox').fill('Archived observation')
  await page.getByRole('button', { name: /Run 1 · xi/ }).click()
  const run = page.getByRole('article', { name: 'Run 1', exact: true })
  const show = run.getByRole('button', { name: 'Show tool activity (4)' })
  expect(cursors).toEqual([])
  await show.click()
  await expect(run.getByRole('alert')).toBeVisible()
  await expect(run.locator('.tool-step')).toHaveCount(0)
  await show.press('Enter')
  const hide = run.getByRole('button', { name: 'Hide tool activity' })
  await expect(hide).toBeFocused()
  await expect(run.locator('.tool-step')).toHaveCount(2)
  const rows = run.locator('.tool-step, #event-2')
  await expect(rows.nth(0)).toContainText('first command')
  await expect(rows.nth(1)).toContainText('Archived observation')
  await expect(rows.nth(2)).toContainText('second command')
  await hide.click()
  await show.click()
  await expect(run.locator('.tool-step')).toHaveCount(2)
  expect(cursors).toEqual([0, 3, 0, 3])
})

for (const target of ['follow-up', 'queue'] as const) {
  test(
    'retries the original ' + target + ' after a lost acknowledgement and a different run starts',
    async ({ page }) => {
      const session = {
        id: 's',
        environment_id: 'e',
        environment_name: 'Lab',
        repositories: [],
        title: 'Delivery recovery',
        created_at: 'today',
        deleting: false,
      }
      const original = {
        id: 'a',
        prompt: 'Original task',
        status: 'running',
        follow_ups: [],
        created_at: 'today',
      }
      const replacement = { ...original, id: 'b', prompt: 'Next task' }
      const sent: { path: string; key: string; prompt: string }[] = []
      await page.route('**/api/**', async (route) => {
        const path = new URL(route.request().url()).pathname
        if (path.endsWith('/events')) return
        if (route.request().method() === 'POST') {
          const { submission_id, prompt } = route.request().postDataJSON()
          sent.push({ path, key: submission_id, prompt })
          if (sent.length === 1) return route.fulfill({ status: 504, body: 'Gateway timeout' })
          return route.fulfill(
            target === 'follow-up'
              ? { status: 202, body: '' }
              : { status: 202, json: { run: replacement } },
          )
        }
        const runs = sent.length
          ? [{ ...original, status: 'interrupted' }, replacement]
          : [original]
        if (path.endsWith('/sessions/s'))
          return route.fulfill({ json: { session, runs, events: [] } })
        if (path.endsWith('/runs')) return route.fulfill({ json: { runs } })
        if (path.endsWith('/publication-approvals'))
          return route.fulfill({ json: { pending: [], grants: [] } })
        return route.fulfill({ json: { sessions: [session], environments: [] } })
      })
      await page.goto('http://localhost:5174/sessions/s')
      const input = page.getByRole('textbox', { name: 'Instruction' })
      await input.fill('Keep the original destination')
      await page
        .getByRole('button', { name: target === 'queue' ? 'Queue next run' : 'Add to current run' })
        .click()
      await expect(page.getByRole('alert')).toContainText('Delivery could not be confirmed')
      await page.reload()
      await expect(page.getByText('Next task', { exact: true })).toBeVisible()
      await expect(page.getByRole('button', { name: 'Retry delivery' })).toBeVisible()
      await expect(input).toHaveValue('Keep the original destination')
      await input.press('Control+Enter')
      await expect(input).toHaveValue('')
      expect(sent).toHaveLength(2)
      expect(sent[1]).toEqual(sent[0])
      expect(sent[0].key).toBeTruthy()
      expect(sent[0].path).toBe(
        target === 'queue' ? '/api/sessions/s/messages' : '/api/sessions/s/runs/a/follow-ups',
      )
    },
  )
}

test('keeps a rejected follow-up editable for a new queued instruction', async ({ page }) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Expired run',
    created_at: 'today',
    deleting: false,
  }
  const run = {
    id: 'a',
    prompt: 'Original task',
    status: 'running',
    follow_ups: [],
    created_at: 'today',
  }
  let rejected = false
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return
    if (path.endsWith('/follow-ups')) {
      rejected = true
      return route.fulfill({ status: 409, json: { detail: 'The run has already finished.' } })
    }
    const runs = [{ ...run, status: rejected ? 'completed' : 'running' }]
    if (path.endsWith('/sessions/s')) return route.fulfill({ json: { session, runs, events: [] } })
    if (path.endsWith('/runs')) return route.fulfill({ json: { runs } })
    if (path.endsWith('/messages')) return route.fulfill({ status: 202, json: { run } })
    if (path.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  const input = page.getByRole('textbox', { name: 'Instruction' })
  await input.fill('Keep this useful instruction')
  await page.getByRole('button', { name: 'Add to current run' }).click()
  await expect(page.getByRole('alert')).toHaveText('The run has already finished.')
  await expect(input).toHaveValue('Keep this useful instruction')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(input).toHaveValue('')
})

test('remembers archived search characters and reads only plausible bodies', async ({ page }) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Archive',
    created_at: 'today',
    deleting: false,
  }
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
      return route.fulfill({ json: { session, runs, events } })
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
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Reading history',
    created_at: 'today',
    deleting: false,
  }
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
      return route.fulfill({ json: { session, runs, events } })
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
  await expect(page.getByRole('article')).toHaveCount(50)
  expect(requested.length).toBeLessThan(15)
  expect(requested).not.toContain('48')
  await page.locator('#event-48').scrollIntoViewIfNeeded()
  await expect(page.locator('#event-48')).toContainText('Archive 48')
  expect(requested.length).toBeLessThan(30)
})

test('restores an archived follow-up for search and retains its full Markdown on refresh', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Old instructions',
    created_at: 'today',
    deleting: false,
  }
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
      return route.fulfill({ json: { session, runs, events } })
    }
    if (url.pathname.endsWith('/instruction-text')) {
      const request = route.request().postDataJSON()
      expect(request.ids).toEqual(['f'])
      if (request.characters_only) {
        expect(request.bucketed).toBe(true)
        const mask = [...'archived decision'].reduce(
          (bits, c) => bits | (1n << BigInt(c.codePointAt(0)! % 960)),
          0n,
        )
        return route.fulfill({ json: { f: '~' + mask.toString(16) } })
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

test('recovers undelivered text into a draft without submitting it', async ({ page }) => {
  const session = {
    id: 's',
    environment_id: 'e',
    environment_name: 'Lab',
    repositories: [],
    title: 'Recovery',
    created_at: 'today',
    deleting: false,
  }
  const prompt = 'Preserve **both**\nlines.'
  const followUps = [
    { id: 'f', prompt, delivered: false },
    { id: 'g', prompt: 'Already received', delivered: true },
  ]
  const runs = [
    {
      id: 'r',
      prompt: 'Review',
      status: 'interrupted',
      created_at: 'today',
      follow_ups: followUps,
    },
  ]
  const events = followUps.map((follow, i) => ({
    id: i + 1,
    run_id: 'r',
    kind: 'follow_up_accepted',
    text: '',
    detail: follow.id,
    repository: null,
  }))
  let submissions = 0
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/events')) return
    if (path.endsWith('/messages') || path.endsWith('/follow-ups')) submissions++
    if (path.endsWith('/sessions/s')) return route.fulfill({ json: { session, runs, events } })
    if (path.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await page.goto('http://localhost:5174/sessions/s')
  const composer = page.getByRole('textbox', { name: 'Instruction', exact: true })
  await expect(page.getByRole('button', { name: 'Use in draft' })).toHaveCount(1)
  await page.getByRole('button', { name: 'Use in draft' }).click()
  await expect(composer).toBeFocused()
  await expect(composer).toHaveValue(prompt)
  await composer.fill('Existing draft')
  await page.getByRole('button', { name: 'Append to draft' }).click()
  await page.reload()
  await expect(composer).toHaveValue('Existing draft\n\n' + prompt)
  expect(submissions).toBe(0)
})

for (const outcome of ['accepted', 'rejected'] as const) {
  test(`reconciles ${outcome} instructions after leaving and reopening its session`, async ({
    page,
  }) => {
    const session = {
      id: 's',
      environment_id: 'e',
      environment_name: 'Lab',
      repositories: [],
      title: 'Instruction acknowledgement',
      created_at: 'today',
      deleting: false,
    }
    const prompt = 'Keep this instruction until the server answers.'
    const run = {
      id: 'received',
      prompt,
      status: 'completed',
      follow_ups: [],
      created_at: 'today',
    }
    let release = () => {}
    const ready = new Promise<void>((resolve) => {
      release = resolve
    })
    let runs: (typeof run)[] = []

    await page.route('**/api/**', async (route) => {
      const url = new URL(route.request().url())
      if (url.pathname.endsWith('/messages')) {
        await ready
        if (outcome === 'rejected') {
          return route.fulfill({ status: 409, json: { detail: 'Instruction rejected' } })
        }
        runs = [run]
        return route.fulfill({ status: 202, json: { run } })
      }
      if (url.pathname.endsWith('/events')) return
      if (url.pathname.endsWith('/sessions/s')) {
        return route.fulfill({ json: { session, runs, events: [] } })
      }
      if (url.pathname.endsWith('/runs')) return route.fulfill({ json: { runs } })
      if (url.pathname.endsWith('/publication-approvals')) {
        return route.fulfill({ json: { pending: [], grants: [] } })
      }
      return route.fulfill({ json: { sessions: [session], environments: [] } })
    })

    try {
      await page.goto('http://localhost:5174/sessions/s')
      const input = page.getByRole('textbox', { name: 'Instruction' })
      await input.fill(prompt)
      await Promise.all([
        page.waitForRequest('**/api/sessions/s/messages'),
        page.getByRole('button', { name: 'Send instruction' }).click(),
      ])

      await page.getByRole('link', { name: 'Environments' }).click()
      await expect(page.getByRole('heading', { name: 'Environments' })).toBeVisible()
      await page.getByRole('link', { name: session.title }).click()
      await expect(input).toHaveValue(prompt)
      await expect(page.getByRole('button', { name: 'Sending…' })).toBeDisabled()
      await expect(page.getByRole('button', { name: 'Retry delivery' })).toHaveCount(0)

      const acknowledgement = page.waitForResponse('**/api/sessions/s/messages')
      release()
      await acknowledgement
      await expect(page.getByRole('button', { name: 'Send instruction' })).toBeVisible()
      await expect(input).toHaveValue(outcome === 'accepted' ? '' : prompt)
      if (outcome === 'rejected') {
        await expect(page.getByRole('alert')).toContainText('Instruction rejected')
      }

      await page.reload()
      await expect(input).toHaveValue(outcome === 'accepted' ? '' : prompt)
      await expect(page.getByRole('button', { name: 'Send instruction' })).toBeVisible()
    } finally {
      release()
    }
  })
}
