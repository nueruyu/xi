import { expect, test } from '@playwright/test'
import { sessionResponse } from './session-response'

test('updates the title and removes an externally revoked grant in an idle session', async ({
  page,
}) => {
  const session = sessionResponse('Initial title', {
    repositories: ['example/one'],
    created_at: '2026-01-01T00:00:00Z',
  })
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

test('reconnects a silent stream from its cursor after the API recovers an interrupted run', async ({
  page,
}) => {
  const session = sessionResponse('Recover work', { created_at: '2026-01-01T00:00:00Z' })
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
    if (url.pathname.endsWith('/runs')) {
      const usage = {
        requests: 2,
        tool_calls: 1,
        input_tokens: 100,
        output_tokens: 20,
        cache_read_tokens: 10,
        cache_write_tokens: 0,
        reasoning_tokens: 4,
        cost_usd: '0.00034',
      }
      return route.fulfill({
        json: {
          runs: [{ ...run, status: 'interrupted', usage }],
          session_usage: { recorded: usage, missing_runs: 0 },
        },
      })
    }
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
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  await page.getByRole('tab', { name: 'Usage', exact: true }).click()
  const usagePanel = page.getByRole('tabpanel', { name: 'Usage' })
  await expect(usagePanel.getByText('$0.00034', { exact: true })).toBeVisible()
  await expect(usagePanel.getByText('Model requests', { exact: true })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByText('Run cost · $0.00034', { exact: true })).toBeVisible()
  await expect(composer).toHaveValue('Continue')
  expect(cursors.slice(0, 2)).toEqual(['1', '1'])
  expect(detailReads).toBe(1)
})

test('catches up from the last cursor while streaming is unavailable', async ({ page }) => {
  const session = sessionResponse('Offline stream', { created_at: '2026-01-01T00:00:00Z' })
  const run = { id: 'r', prompt: 'Work', follow_ups: [], created_at: session.created_at }
  const initial = {
    id: 1,
    run_id: 'r',
    kind: 'started',
    text: 'Started',
    repository: null,
    detail: null,
  }
  const missed = { ...initial, id: 2, kind: 'completed', text: 'Finished offline' }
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
      return route.fulfill({ json: { events: [missed] } })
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
            last_event_id: changed ? 2 : 1,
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
  await expect.poll(() => streamStarts).toContain(2)
  expect(details).toBe(1)
  expect(pages).toEqual([1])
})

test('follows a growing generation preview only while reading the latest run', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  const session = sessionResponse('Streaming history')
  const runs = Array.from({ length: 60 }, (_, index) => ({
    id: 'r' + index,
    prompt: 'Task ' + index,
    status: index === 59 ? 'running' : 'completed',
    created_at: session.created_at,
    follow_ups: [],
  }))
  const events = ['Opening the session workspace.', 'Repositories are ready.'].map(
    (text, index) => ({
      id: index + 1,
      run_id: 'r59',
      kind: 'workspace',
      text,
      detail: null,
      repository: null,
    }),
  )
  await page.addInitScript(() => {
    const NativeEventSource = window.EventSource
    window.EventSource = class extends NativeEventSource {
      constructor(url: string | URL, options?: EventSourceInit) {
        super(url, options)
        queueMicrotask(() => this.dispatchEvent(new Event('open')))
        for (const name of ['generation_preview', 'workspace_opening']) {
          window.addEventListener(`test-${name}`, (event) => {
            this.dispatchEvent(
              new MessageEvent(name, { data: JSON.stringify((event as CustomEvent).detail) }),
            )
          })
        }
      }
    }
  })
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) {
      expect(url.searchParams.get('include_preview')).toBe('true')
      expect(url.searchParams.get('include_reasoning_preview')).toBe('true')
      return
    }
    if (url.pathname.endsWith('/sessions/s'))
      return route.fulfill({ json: { session, runs, events } })
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  const emit = (
    text: string | null,
    toolName: string | null = null,
    kind?: 'text' | 'reasoning' | 'tool',
  ) =>
    page.evaluate(
      ({ body, toolName, kind }) => {
        window.dispatchEvent(
          new CustomEvent('test-generation_preview', {
            detail: body === null ? null : { run_id: 'r59', tool_name: toolName, text: body, kind },
          }),
        )
      },
      { body: text, toolName, kind },
    )
  const emitOpening = (runId: string | null) =>
    page.evaluate((id) => {
      window.dispatchEvent(new CustomEvent('test-workspace_opening', { detail: id }))
    }, runId)

  await page.goto('http://localhost:5174/sessions/s')
  const panel = page.getByRole('region', { name: 'Conversation' })
  await expect(panel.getByText('Task 59', { exact: true })).toBeInViewport()
  const bottomGap = () =>
    panel.evaluate((node) => node.scrollHeight - node.scrollTop - node.clientHeight)
  const thinking = panel.getByRole('status').filter({ hasText: 'Thinking' })
  await expect(thinking).toBeInViewport()
  for (const event of events)
    await expect(panel.getByText(event.text, { exact: true })).toHaveCount(0)
  const opening = panel.getByRole('status').filter({ hasText: 'Opening the session workspace' })
  await emitOpening('r59')
  await expect(opening).toBeInViewport()
  await expect(thinking).toBeHidden()
  await emitOpening(null)
  await expect(opening).toHaveCount(0)
  await expect(thinking).toBeInViewport()
  await expect(thinking.locator('i').first()).toHaveCSS('animation-name', 'agent-thinking-dot')
  await page.clock.install()
  await page.clock.pauseAt(new Date(Date.now() + 1000))
  const patch = 'command: xic apply-patch <<EOF\n+ const writable = true\nEOF'
  const patchPreview = panel.locator('.generation-preview pre')
  await emit(patch, 'shell')
  const toolActivity = panel.locator('[data-slot="run-activity"] > summary')
  await expect(toolActivity).toHaveText('Activity · Preparing shell')
  await toolActivity.press('Enter')
  await expect(patchPreview).toHaveText(/.+/)
  const first = (await patchPreview.textContent())!
  expect(patch.startsWith(first)).toBe(true)
  await expect(thinking).toBeHidden()
  await page.clock.runFor(64)
  const partial = (await patchPreview.textContent())!
  expect(partial.length).toBeGreaterThan(first.length)
  expect(partial.length).toBeLessThan(patch.length)
  expect(patch.startsWith(partial)).toBe(true)
  await page.clock.runFor(200)
  await expect(patchPreview).toHaveText(patch)
  const largePatch = patch + 'x'.repeat(1000)
  await emit(largePatch, 'shell')
  await expect(patchPreview).toHaveText(largePatch)
  await emit(null)
  await expect(thinking).toBeVisible()
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(thinking.locator('i').first()).toHaveCSS('animation-name', 'agent-thinking-dot')
  await emit(patch, 'shell')
  await expect(patchPreview).toHaveText(/^c(o)?$/)
  await page.clock.runFor(220)
  await expect(patchPreview).toHaveText(patch)
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await emit('First streamed line')
  const responsePreview = panel.locator('.generation-preview > div')
  await expect(responsePreview).toHaveText(/^F(i)?$/)
  await emit('Replacement')
  await expect(responsePreview).toHaveText('Replacement')
  await page.clock.resume()
  await emit('First streamed line')
  await expect(panel.getByText('First streamed line', { exact: true })).toBeInViewport()
  const initialHeight = await panel.evaluate((node) => node.scrollHeight)
  await emit('Long preview line\n'.repeat(100))
  await expect
    .poll(() => panel.evaluate((node) => node.scrollHeight))
    .toBeGreaterThan(initialHeight + 500)
  await expect.poll(bottomGap).toBeLessThan(3)

  const earlierInstruction = panel.getByText('Task 58', { exact: true })
  await earlierInstruction.scrollIntoViewIfNeeded()
  const jump = page.getByRole('button', { name: 'Jump to latest' })
  await expect(jump).toBeVisible()
  await expect(earlierInstruction).toBeInViewport()
  const instructionTop = () =>
    earlierInstruction.evaluate((node) => node.getBoundingClientRect().top)
  const readingPosition = await instructionTop()
  const beforeExpansion = await panel.evaluate((node) => node.scrollHeight)
  await emit('Longer preview line\n'.repeat(200))
  await expect(responsePreview).toContainText('Longer preview line')
  await expect
    .poll(() => panel.evaluate((node) => node.scrollHeight))
    .toBeGreaterThan(beforeExpansion + 500)
  await expect.poll(instructionTop).toBeCloseTo(readingPosition, 0)
  await expect(jump).toBeVisible()
  await jump.click()
  await expect.poll(bottomGap).toBeLessThan(3)
  await expect(panel.locator('.generation-preview')).toContainText('Longer preview line')
  await emit('Inspect the workspace.', null, 'reasoning')
  const reasoning = panel.locator('.reasoning-preview')
  await expect(reasoning.getByText('Reasoning', { exact: true })).toBeVisible()
  await expect(reasoning).toContainText('Inspect the workspace.')
  await emit('Regular answer.', null, 'text')
  await expect(reasoning).toHaveCount(0)
  await expect(responsePreview).toHaveText('Regular answer.')
})
