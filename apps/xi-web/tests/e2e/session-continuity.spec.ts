import { expect, test } from '@playwright/test'

const preview = {
  id: 'preview', name: 'Example workspace', repositories: ['example/xi', 'example/tools'],
}
const timestamp = '2026-01-01T00:00:00Z'

function session(id: string, title: string) {
  return { id, title, environmentId: preview.id, environmentName: preview.name,
    repositories: preview.repositories, createdAt: timestamp, deleting: false }
}

function history() {
  const runs = Array.from({ length: 40 }, (_, n) => ({
    id: `run-${n}`, prompt: `Instruction ${n}`, status: 'completed',
    createdAt: timestamp, followUps: [],
  }))
  const events = runs.map((run, n) => ({
    id: n + 1, runId: run.id, kind: 'completed',
    text: `Result ${n}: ${'Longer response. '.repeat(30)}`, detail: null, repository: null,
  }))
  const others = Array.from({ length: 30 }, (_, n) => ({
    session: session(`session-${n}`, `Session ${n}`), runs: [], events: [],
  }))
  return [...others, { session: session('long', 'Long history'), runs, events }]
}

test('keeps session controls on screen and preserves the reader’s scroll position', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.addInitScript((items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)), history())
  await page.goto('/sessions/long')
  const panel = page.getByRole('tabpanel', { name: 'Conversation' })
  await expect(panel.getByText('Instruction 39', { exact: true })).toBeInViewport()
  await expect(page.getByRole('tab', { name: 'Changes' })).toBeInViewport()
  await expect(page.getByRole('textbox', { name: 'Instruction' })).toBeInViewport()
  await panel.evaluate((node) => { node.scrollTop = 0 })
  await expect(page.getByRole('button', { name: 'Jump to latest' })).toBeVisible()
  await expect(panel.getByText('Instruction 0', { exact: true })).toBeInViewport()
  await page.getByRole('tab', { name: 'Changes' }).click()
  await page.getByRole('tab', { name: 'Conversation' }).click()
  await expect(panel.getByText('Instruction 0', { exact: true })).toBeInViewport()
  await page.getByRole('textbox', { name: 'Instruction' }).fill('A new instruction')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(panel.getByText('A new instruction', { exact: true })).toBeInViewport()
})

test('opens sessions on a narrow screen without scrolling past the sidebar', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.addInitScript((items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)), history())
  await page.goto('/sessions/long')
  const toggle = page.getByRole('button', { name: 'Toggle sessions sidebar' })
  const close = page.getByRole('button', { name: 'Close sessions sidebar' })
  const input = page.getByRole('textbox', { name: 'Instruction' })
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByRole('heading', { name: 'Long history' })).toBeInViewport()
  await expect(input).toBeInViewport()
  await input.fill('My unsent draft')
  await toggle.click()
  await expect(close).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(toggle).toBeFocused()
  await toggle.click()
  await page.getByRole('link', { name: 'Session 29', exact: true }).click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(input).toHaveValue('')
  await toggle.click()
  await page.getByRole('link', { name: 'Long history', exact: true }).click()
  await expect(input).toHaveValue('My unsent draft')
})

test('cancels a single queued run without stopping or losing the current run', async ({ page }) => {
  await page.addInitScript((items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)), history().slice(0, 1))
  await page.goto('/sessions/session-0')
  const input = page.getByRole('textbox', { name: 'Instruction' })
  await input.fill('Open a pull request')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  await page.getByRole('button', { name: 'Review commit', exact: true }).click()
  const review = page.getByRole('dialog', { name: 'Review commit' })
  await expect(review.getByLabel('Proposed changes')).toContainText('+new_value = 2')
  await review.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(review).toBeHidden()
  await input.fill('Do not execute this')
  await page.getByRole('button', { name: 'Queue next run' }).click()
  const queued = page.locator('.run').filter({ hasText: 'Do not execute this' })
  await queued.getByRole('button', { name: 'Cancel queued run' }).click()
  await expect(queued.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  await page.getByRole('button', { name: 'Deny', exact: true }).click()
  await expect(page.locator('.run').first().getByText('completed', { exact: true })).toBeVisible()
  await expect(queued.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(queued.getByText('Running shell', { exact: true })).toHaveCount(0)
})

test('finds another session needing approval from a collapsed sidebar', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript((items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)), history().slice(0, 2))
  await page.goto('/sessions/session-0')
  await page.getByRole('textbox', { name: 'Instruction' }).fill('Open a pull request')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  const toggle = page.getByRole('button', { name: 'Toggle sessions sidebar' })
  await toggle.click()
  await page.getByRole('link', { name: 'Session 1', exact: true }).click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  const shortcut = page.getByRole('link', { name: 'Open Session 0, waiting for approval' })
  await expect(shortcut).toBeInViewport()
  await shortcut.click()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
})

test('keeps unsaved environment edits while switching and confirms saving', async ({ page }) => {
  await page.goto('/environments')
  const name = page.getByLabel('Environment name')
  await page.getByRole('button', { name: /Example workspace 2 repositories/ }).click()
  await name.fill('Unsaved name')
  await page.getByRole('button', { name: 'New environment', exact: true }).click()
  await name.fill('Separate draft')
  await page.getByRole('button', { name: /Example workspace 2 repositories/ }).click()
  await expect(name).toHaveValue('Unsaved name')
  await page.getByRole('button', { name: 'Save environment' }).click()
  await expect(page.getByRole('status')).toContainText('Saved Unsaved name.')
  await expect(name).toHaveValue('Unsaved name')
  await page.getByRole('button', { name: 'New environment · Draft', exact: true }).click()
  await expect(name).toHaveValue('Separate draft')
})
