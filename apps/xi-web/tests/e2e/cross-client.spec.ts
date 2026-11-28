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
      expect(url.searchParams.get('defer_patches')).toBe('true')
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
