import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { wireConversationPage } from '../api-fixtures'
import { sessionResponse } from './session-response'

test('copies and downloads the same complete history, including archived tools', async ({
  context,
  page,
}) => {
  const session = sessionResponse('Review the tests', { repositories: ['example/xi'] })
  const runs = ['old', 'new'].map((id) => ({
    id,
    prompt: `Instruction for ${id}`,
    status: 'completed',
    created_at: session.created_at,
    follow_ups: [],
  }))
  const base = { run_id: 'old', text: 'shell', repository: null, tool_call_id: 'call-1' }
  const output = 'start\n' + 'x'.repeat(5000) + '\n[Output truncated]\nend\n```'
  const events = [
    { ...base, id: 1, kind: 'tool_call', detail: '{"command":"run tests"}' },
    { ...base, id: 2, kind: 'tool_started', detail: null },
    {
      ...base,
      id: 3,
      kind: 'tool_result',
      detail: JSON.stringify({ stdout: output, stderr: 'error detail', exit_code: 9 }),
    },
  ]
  let fullReads = 0
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return
    if (url.pathname.endsWith('/publication-approvals'))
      return route.fulfill({ json: { pending: [], grants: [] } })
    if (url.pathname.endsWith('/conversation'))
      return route.fulfill({
        json: wireConversationPage(session, runs, [
          { ...base, id: 3, kind: 'tool_history', text: '3', detail: null },
        ]),
      })
    if (url.pathname.endsWith('/sessions/s')) {
      if (++fullReads === 1)
        return route.fulfill({ status: 503, json: { detail: 'History unavailable' } })
      return route.fulfill({ json: { session, runs, events } })
    }
    return route.fulfill({ json: { sessions: [session], environments: [] } })
  })
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.goto('http://localhost:5174/sessions/s')
  const menu = page.getByRole('button', { name: 'Session actions' })
  await menu.click()
  const trigger = page.getByRole('menuitem', { name: 'Export session' })
  await expect(trigger).toBeVisible()
  expect(fullReads).toBe(0)
  await trigger.click()
  await expect(page.getByRole('alert')).toHaveText('History unavailable')
  await expect(page.getByRole('button', { name: 'Copy Markdown' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Retry export' }).click()
  await page.getByRole('button', { name: 'Copy Markdown' }).click()
  const copied = await page.evaluate(() => navigator.clipboard.readText())
  const downloaded = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download .md' }).click()
  const file = await downloaded
  expect(file.suggestedFilename()).toBe('xi-session-s.md')
  expect(await readFile((await file.path())!, 'utf8')).toBe(copied)
  for (const text of [
    'Instruction for old',
    'Instruction for new',
    'Tool call · shell',
    'Call: call-1',
    '{"command":"run tests"}',
    'Exit code: 9',
    output,
    'error detail',
  ])
    expect(copied).toContain(text)
  expect(fullReads).toBe(2)
  await page.keyboard.press('Escape')
  await menu.click()
  await trigger.click()
  await expect(page.getByRole('button', { name: 'Copy Markdown' })).toBeVisible()
  expect(fullReads).toBe(3)

  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: () => Promise.reject(new Error('Clipboard unavailable')) },
    })
  })
  await page.getByRole('button', { name: 'Copy Markdown' }).click()
  const manual = page.getByRole('textbox', { name: 'Text to copy' })
  await expect(manual).toBeFocused()
  await expect(manual).toHaveValue(copied)
})
