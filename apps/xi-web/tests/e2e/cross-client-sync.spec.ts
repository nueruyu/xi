import { expect, test } from '@playwright/test'
import { wireRunPage } from '../api-fixtures'
import { sessionResponse } from './session-response'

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
    if (url.pathname.endsWith('/run-page'))
      return route.fulfill({ json: wireRunPage(session, runs, events, url.searchParams) })
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  let clockPaused = false
  const emit = async (
    text: string | null,
    toolName: string | null = null,
    kind?: 'text' | 'reasoning' | 'tool',
  ) => {
    await page.evaluate(
      ({ body, toolName, kind }) => {
        window.dispatchEvent(
          new CustomEvent('test-generation_preview', {
            detail: body === null ? null : { run_id: 'r59', tool_name: toolName, text: body, kind },
          }),
        )
      },
      { body: text, toolName, kind },
    )
    // The history cache notifies subscribers on the next timer tick.
    if (clockPaused) await page.clock.runFor(1)
  }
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
  clockPaused = true
  const patch = 'command: xic apply-patch <<EOF\n+ const writable = true\nEOF'
  const patchPreview = panel.locator('.generation-preview pre')
  await emit(patch, 'shell')
  const toolActivity = panel.locator('[data-slot="run-activity-heading"]')
  await expect(toolActivity).toHaveText('Activity · Preparing shell')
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
  clockPaused = false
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
  const reasoning = panel.locator('[data-slot="reasoning-step"] > summary')
  await expect(toolActivity).toContainText('Thinking…')
  await expect(reasoning).toContainText('Inspect the workspace.')
  const step = panel.locator('[data-slot="reasoning-step"]')
  await expect(step).not.toHaveAttribute('open')
  await expect(toolActivity.locator('i').first()).toHaveCSS('animation-name', 'agent-thinking-dot')
  const height = () => step.evaluate((node) => node.getBoundingClientRect().height)
  const collapsedHeight = await height()
  await emit('Long reasoning line\n'.repeat(100), null, 'reasoning')
  await expect(reasoning).toContainText('Long reasoning line')
  await expect(step).not.toHaveAttribute('open')
  await expect.poll(height).toBe(collapsedHeight)
  await emit('Regular answer.', null, 'text')
  await expect(reasoning).toHaveCount(0)
  await expect(responsePreview).toHaveText('Regular answer.')
})
