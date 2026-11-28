import { expect, test } from '@playwright/test'
import { sessionResponse } from './session-response'

for (const target of ['follow-up', 'queue'] as const) {
  test(
    'retries the original ' + target + ' after a lost acknowledgement and a different run starts',
    async ({ page }) => {
      const session = sessionResponse('Delivery recovery')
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
  const session = sessionResponse('Expired run')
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

test('recovers undelivered text into a draft without submitting it', async ({ page }) => {
  const session = sessionResponse('Recovery')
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
    const session = sessionResponse('Instruction acknowledgement')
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
