import { expect, test, type Locator } from '@playwright/test'

const preview = {
  id: 'preview',
  name: 'Example workspace',
  repositories: ['example/xi', 'example/tools'],
}
const timestamp = '2026-01-01T00:00:00Z'

function session(id: string, title: string) {
  return {
    id,
    title,
    environmentId: preview.id,
    environmentName: preview.name,
    repositories: preview.repositories,
    createdAt: timestamp,
    deleting: false,
  }
}

function history() {
  const runs = Array.from({ length: 40 }, (_, n) => ({
    id: `run-${n}`,
    prompt: `Instruction ${n}`,
    status: 'completed',
    createdAt: timestamp,
    followUps: [],
  }))
  const events = runs.map((run, n) => ({
    id: n + 1,
    runId: run.id,
    kind: 'completed',
    text: `Result ${n}: ${'Longer response. '.repeat(30)}`,
    detail: null,
    repository: null,
  }))
  const others = Array.from({ length: 30 }, (_, n) => ({
    session: session(`session-${n}`, `Session ${n}`),
    runs: [],
    events: [],
  }))
  return [...others, { session: session('long', 'Long history'), runs, events }]
}

test('keeps session controls on screen and preserves the reader’s scroll position', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.addInitScript(
    (items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)),
    history(),
  )
  await page.goto('/sessions/long')
  const panel = page.getByRole('region', { name: 'Conversation' })
  await expect(panel.getByText('Instruction 39', { exact: true })).toBeInViewport()
  await expect(page.getByRole('button', { name: 'Session details', exact: true })).toBeInViewport()
  await expect(page.getByRole('textbox', { name: 'Instruction' })).toBeInViewport()
  await panel.evaluate((node) => {
    node.scrollTop = 0
  })
  await expect(page.getByRole('button', { name: 'Jump to latest' })).toBeVisible()
  await expect(panel.getByText('Instruction 0', { exact: true })).toBeInViewport()
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  await page.getByRole('button', { name: 'Close session details' }).click()
  await expect(panel.getByText('Instruction 0', { exact: true })).toBeInViewport()
  await page.getByRole('textbox', { name: 'Instruction' }).fill('A new instruction')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(panel.getByText('A new instruction', { exact: true })).toBeInViewport()
})

test('returns to the same reading position and draft after a full-width mobile review', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(
    (items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)),
    history(),
  )
  await page.goto('/sessions/long')
  const panel = page.getByRole('region', { name: 'Conversation' })
  const draft = page.getByRole('textbox', { name: 'Instruction' })
  await expect(panel.getByText('Instruction 39', { exact: true })).toBeInViewport()
  await draft.fill('Keep this draft')
  await panel.evaluate((node) => {
    node.scrollTop = Math.floor(node.scrollHeight / 2)
  })
  await expect(page.getByRole('button', { name: 'Jump to latest' })).toBeVisible()
  const position = await panel.evaluate((node) => node.scrollTop)
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  await expect(panel).toBeHidden()
  await expect(draft).toBeHidden()
  await expect(page.getByRole('button', { name: 'Expand session details' })).toBeHidden()
  await page.getByRole('button', { name: 'Close session details' }).click()
  await expect(draft).toHaveValue('Keep this draft')
  await expect.poll(() => panel.evaluate((node) => node.scrollTop)).toBe(position)
})

test('scrolls the conversation from both outer margins and keeps the reading column aligned', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 800 })
  await page.addInitScript(
    (items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)),
    history(),
  )
  await page.goto('/sessions/long')
  const panel = page.getByRole('region', { name: 'Conversation' })
  await expect(panel.getByText('Instruction 39', { exact: true })).toBeInViewport()
  const main = await page.getByRole('main').boundingBox()
  const composer = await page.locator('.composer-wrap').boundingBox()
  const row = await panel.locator('article').last().boundingBox()
  const feed = await panel.boundingBox()
  if (!main || !composer || !row || !feed) throw new Error('Session layout is missing')
  expect(composer.width).toBe(860)
  expect(row.x).toBe(composer.x)
  const scrollbarWidth = feed.width - (await panel.evaluate((node) => node.clientWidth))
  expect(row.width).toBe(composer.width - scrollbarWidth)

  const scrollTop = () => panel.evaluate((node) => node.scrollTop)
  const y = feed.y + feed.height / 2
  const start = await scrollTop()
  await page.mouse.move(main.x + 20, y)
  await page.mouse.wheel(0, -300)
  await expect.poll(scrollTop).toBeLessThan(start)
  const afterLeftWheel = await scrollTop()
  await page.mouse.move(main.x + main.width - 20, y)
  await page.mouse.wheel(0, 300)
  await expect.poll(scrollTop).toBeGreaterThan(afterLeftWheel)
})

test('opens sessions on a narrow screen without scrolling past the sidebar', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.addInitScript(
    (items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)),
    history(),
  )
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
  await page.addInitScript(
    (items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)),
    history().slice(0, 1),
  )
  await page.goto('/sessions/session-0')
  const input = page.getByRole('textbox', { name: 'Instruction' })
  await input.fill('Open a pull request')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  await page.getByRole('button', { name: 'Review request', exact: true }).click()
  const review = page.getByRole('dialog', { name: 'Review request' })
  await expect(review.getByLabel('Proposed changes')).toContainText('+new_value = 2')
  await review.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(review).toBeHidden()
  await input.fill('Do not execute this')
  await page.getByRole('button', { name: 'Queue next run' }).click()
  const queued = page.locator('.run').filter({ hasText: 'Do not execute this' })
  await queued.getByRole('button', { name: 'Cancel queued run' }).click()
  await expect(queued.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  await page.getByRole('button', { name: 'Review request' }).click()
  await page.getByRole('button', { name: 'Deny', exact: true }).click()
  await expect(page.locator('.run').first().getByText('completed', { exact: true })).toBeVisible()
  await expect(queued.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(queued.getByText('Tool call · shell', { exact: true })).toHaveCount(0)
})

test('finds another session needing approval from a collapsed sidebar', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(
    (items) => localStorage.setItem('xi.mock.sessions', JSON.stringify(items)),
    history().slice(0, 2),
  )
  await page.goto('/sessions/session-0')
  await page.getByRole('textbox', { name: 'Instruction' }).fill('Open a pull request')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Open Session 0, waiting for approval' }),
  ).toHaveCount(0)
  const toggle = page.getByRole('button', { name: 'Toggle sessions sidebar' })
  await toggle.click()
  await page.getByRole('link', { name: 'Session 1', exact: true }).click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  const shortcut = page.getByRole('link', { name: 'Open Session 0, waiting for approval' })
  await expect(shortcut).toBeInViewport()
  await shortcut.click()
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
})

test('keeps approval actions and the composer available on short screens', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  const long = session('compact', 'A long session title and enough repositories to wrap the header')
  long.repositories = Array.from(
    { length: 12 },
    (_, n) => `example/repository-with-a-long-name-${n}`,
  )
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { session: long, runs: [], events: [] },
  )
  await page.goto('/sessions/compact')
  const input = page.getByRole('textbox', { name: 'Instruction' })
  await input.fill('Open a pull request')
  await page.getByRole('button', { name: 'Send instruction' }).click()
  const allow = page.getByRole('button', { name: 'Allow once', exact: true })
  const deny = page.getByRole('button', { name: 'Deny', exact: true })
  const stop = page.getByRole('button', { name: 'Stop run' })
  for (const viewport of [
    { width: 320, height: 640 },
    { width: 667, height: 375 },
  ]) {
    await page.setViewportSize(viewport)
    const review = page.getByRole('button', { name: 'Review request' })
    for (const control of [review, stop, input]) await expect(control).toBeInViewport({ ratio: 1 })
    await review.click()
    for (const control of [allow, deny]) await expect(control).toBeInViewport({ ratio: 1 })
    await page.keyboard.press('Escape')
  }
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  await page.getByRole('tab', { name: 'Usage', exact: true }).click()
  await expect(input).toBeHidden()
  const review = page.getByRole('button', { name: 'Review request' })
  await expect(review).toBeInViewport()
  await review.click()
  await expect(allow).toBeInViewport()
  await page.keyboard.press('Escape')
})

test('keeps unsaved environment edits while switching and confirms saving', async ({ page }) => {
  await page.goto('/environments')
  const name = page.getByLabel('Environment name')
  await page.getByRole('button', { name: /Example workspace 2 repositories/ }).click()
  await name.fill('Unsaved name')
  const policy = '[network.allowed_https_hosts]\nadd = ["docs.example.org"]'
  await page.getByLabel('Environment policy (TOML)').fill(policy)
  await expect(page.getByText(/VM HTTPS hosts:/)).toContainText('registry.npmjs.org')
  await name.press('Escape')
  await page.getByRole('button', { name: 'New environment', exact: true }).click()
  await name.fill('Separate draft')
  await page.getByRole('button', { name: 'Close', exact: true }).click()
  await page.getByRole('button', { name: /Example workspace 2 repositories/ }).click()
  await expect(name).toHaveValue('Unsaved name')
  await expect(page.getByLabel('Environment policy (TOML)')).toHaveValue(policy)
  await expect(page.getByText(/VM HTTPS hosts:/)).toContainText('docs.example.org')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByRole('status')).toContainText('Saved Unsaved name.')
  await expect(page.getByRole('dialog')).toBeHidden()
  await page.getByRole('button', { name: 'New environment · Draft', exact: true }).click()
  await expect(name).toHaveValue('Separate draft')
  await page.goto('/')
  await page.getByRole('link', { name: 'Environments' }).click()
  await page.reload()
  await page.getByRole('button', { name: 'New environment · Draft', exact: true }).click()
  await expect(name).toHaveValue('Separate draft')
  await page.getByRole('button', { name: 'Discard edits' }).click()
  await expect(name).toHaveValue('')
  await name.press('Escape')
  await expect(page.getByRole('button', { name: 'New environment', exact: true })).toBeFocused()
})

test('opens standalone tool arguments from a rendered report', async ({ page }) => {
  const [seed] = history().slice(-1)
  const fixture = {
    ...seed,
    runs: [seed.runs[0]],
    events: [
      { ...seed.events[0], kind: 'tool_call', text: 'shell', detail: 'git status' },
      {
        ...seed.events[0],
        id: 2,
        text: '# Result',
      },
    ],
  }
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    fixture,
  )
  await page.goto('/sessions/long')
  const run = page.locator('.run').first()
  await expect(run.getByRole('heading', { name: 'Result' })).toBeVisible()
  await expect(run.getByText('git status', { exact: true })).toBeHidden()
  await run.locator('[data-slot="run-activity"] > summary').click()
  await run.getByText('Tool call · shell', { exact: true }).click()
  await expect(run.getByText('git status', { exact: true })).toBeVisible()
})

test('selects conversation content and file paths independently of workbench controls', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const run = seed.runs[0]
  const event = seed.events[0]
  const patch =
    'diff --git a/main.py b/main.py\n--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-old\n+updated'
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    {
      ...seed,
      runs: [run],
      events: [
        { ...event, kind: 'tool_result', text: 'shell', detail: 'all tests passed' },
        { ...event, id: 2, text: 'Updated **the parser**.' },
        { ...event, id: 3, kind: 'diff', text: patch, repository: 'example/xi' },
      ],
    },
  )
  await page.goto('/sessions/long')

  async function dragText(locator: Locator) {
    await locator.scrollIntoViewIfNeeded()
    const { left, right, y } = await locator.evaluate((node) => {
      window.getSelection()?.removeAllRanges()
      const range = document.createRange()
      range.selectNodeContents(node)
      const rect = range.getBoundingClientRect()
      return { left: rect.left, right: rect.right, y: rect.y + rect.height / 2 }
    })
    await page.mouse.move(left + 1, y)
    await page.mouse.down()
    await page.mouse.move(right + 1, y, { steps: 8 })
    await page.mouse.up()
    return page.evaluate(() => window.getSelection()?.toString())
  }

  await expect(page.getByText('Updated the parser.')).toBeVisible()
  expect(await dragText(page.locator('.user-message > span'))).toBe('')
  expect(await dragText(page.locator('.agent-message .message-markdown p'))).toBe(
    'Updated the parser.',
  )
  await page.locator('[data-slot="run-activity"] > summary').click()
  await page.getByText('Tool result · shell').click()
  expect(await dragText(page.getByText('all tests passed'))).toBe('all tests passed')

  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  const file = page.locator('.file-diff')
  expect(await dragText(file.locator('summary code'))).toBe('main.py')
  await expect(file.locator('pre')).toBeVisible()
  await file.locator('summary code').click()
  await expect(file.locator('pre')).toHaveCount(0)
  await file.locator('summary').press('Enter')
  expect(await dragText(file.locator('.add'))).toContain('+updated')
  expect(await dragText(file.locator('.diff-count'))).toBe('')

  const input = page.getByRole('textbox', { name: 'Instruction' })
  await input.fill('Draft')
  await input.press('Home')
  await input.press('Shift+End')
  await page.keyboard.insertText('Replacement')
  await expect(input).toHaveValue('Replacement')
})

test('keeps system theme live, persists explicit themes, and submits Markdown with Ctrl+Enter', async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    history()[0],
  )
  await page.goto('/sessions/session-0')
  const root = page.locator('html')
  const theme = page.getByRole('button', { name: /^Color theme:/ })
  await expect(root).toHaveAttribute('data-theme', 'dark')
  await page.emulateMedia({ colorScheme: 'light' })
  await expect(root).toHaveAttribute('data-theme', 'light')
  await theme.hover()
  await expect(page.getByRole('tooltip')).toHaveText('Color theme: System')
  await theme.click()
  await expect(page.getByRole('menuitemradio', { name: 'System' })).toBeChecked()
  await page.getByRole('menuitemradio', { name: 'Light' }).click()
  const menu = page.getByRole('menu', { name: 'Color theme' })
  await expect(menu).toBeHidden()
  await expect(theme).toHaveAccessibleName('Color theme: Light')
  await theme.press('Enter')
  await expect(page.getByRole('menuitemradio', { name: 'Light' })).toBeChecked()
  await page.getByRole('menuitemradio', { name: 'Dark' }).click()
  await expect(menu).toBeHidden()
  await page.reload()
  await expect(theme).toHaveAccessibleName('Color theme: Dark')
  await expect(root).toHaveAttribute('data-theme', 'dark')
  const input = page.getByRole('textbox', { name: 'Instruction' })
  await input.fill('**Read this**')
  await input.press('Enter')
  await expect(input).toHaveValue('**Read this**\n')
  await input.dispatchEvent('keydown', { key: 'Enter', ctrlKey: true, isComposing: true })
  await expect(page.locator('.run')).toHaveCount(0)
  await input.press('Control+Enter')
  await expect(page.locator('.user-message strong')).toHaveText('Read this')
  await expect(input).toHaveValue('')
  await expect(page.locator('.run [data-slot="status-indicator"]')).toHaveText('completed')
  await input.fill('Open a pull request')
  await input.press('Control+Enter')
  await expect(page.getByRole('heading', { name: 'Approval required' })).toBeVisible()
  await input.fill('Keep the tests intact')
  await input.press('Control+Enter')
  await expect(page.locator('.follow-up')).toContainText('Keep the tests intact')
  await expect(page.locator('.user-message.follow-up')).toHaveCount(1)
})

test('groups changes by file path, including renames, and expands files independently', async ({
  page,
}) => {
  const item = history()[0]
  const patch = [
    'diff --git a/old file.py b/new file.py',
    'similarity index 100%',
    'rename from old file.py',
    'rename to new file.py',
    'diff --git a/src/main.py b/src/main.py',
    '--- a/src/main.py',
    '+++ b/src/main.py',
    '@@ -1 +1 @@',
    '-return 1',
    '+return 2',
  ].join('\n')
  await page.addInitScript(
    (value) => localStorage.setItem('xi.mock.sessions', JSON.stringify([value])),
    {
      ...item,
      events: [
        { id: 1, runId: 'r', kind: 'diff', text: patch, repository: 'example/xi', detail: null },
      ],
    },
  )
  await page.goto('/sessions/session-0')
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  const rename = page.locator('.file-diff').filter({ hasText: 'new file.py' })
  const source = page.locator('.file-diff').filter({ hasText: 'src/main.py' })
  await expect(rename.locator('summary')).toContainText('new file.py')
  await expect(source.locator('pre')).toHaveCount(0)
  await source.locator('summary').click()
  await expect(source.locator('.diff-line.add')).toHaveText('+return 2')
  await expect(source.locator('.diff-line.remove')).toHaveText('-return 1')
  await expect(source.locator('.diff-line.add .hljs-keyword')).toHaveText('return')
  await expect(source.locator('.diff-line.remove .hljs-number')).toHaveText('1')
  await expect(rename.locator('pre')).toHaveCount(0)
})

test('shows a command, its exit status and its streams in the same disclosure after reload', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const run = { ...seed.runs[0], status: 'interrupted' }
  const event = { ...seed.events[0], text: 'shell', toolCallId: 'first' }
  const detail = JSON.stringify({ command: 'python -m pytest', repository: 'example/xi' })
  const start = '2026-01-01T00:00:00Z'
  const events = [
    { ...event, kind: 'tool_call', observedAt: start, detail },
    {
      ...event,
      id: 2,
      kind: 'tool_result',
      observedAt: '2026-01-01T00:01:09Z',
      detail: JSON.stringify({
        exit_code: 1,
        stdout: 'test_one FAILED',
        stderr: 'missing fixture',
      }),
    },
  ]
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs: [run], events },
  )
  await page.goto('/sessions/long')
  await page.reload()
  await page.locator('[data-slot="run-activity"] > summary').click()
  const shell = page.locator('[data-activity-kind="tool"]')
  await expect(shell.locator('summary')).toContainText('python -m pytest')
  await expect(shell.locator('.tool-state')).toHaveText('Exit 1')
  await expect(shell.locator('.tool-state')).not.toHaveAttribute('data-failed')
  await expect(shell.locator('pre')).toHaveCount(0)
  await shell.locator('summary').press('Enter')
  await expect(shell.locator('pre')).toHaveText([
    'python -m pytest',
    'test_one FAILED',
    'missing fixture',
  ])
  await expect(shell.locator('.tool-repository')).toHaveText('example/xi')
})

test('finds sessions by repository and title, and persists a rename without losing drafts', async ({
  page,
}) => {
  const items = history().slice(0, 3)
  await page.addInitScript((seed) => {
    if (!localStorage.getItem('xi.mock.sessions'))
      localStorage.setItem('xi.mock.sessions', JSON.stringify(seed))
  }, items)
  await page.goto('/sessions/session-0')
  const composer = page.getByRole('textbox', { name: 'Instruction' })
  await composer.fill('Unsent work')
  await composer.press('Control+k')
  const search = page.getByRole('dialog', { name: 'Find session' })
  await expect(search).toBeHidden()
  const trigger = page.getByRole('button', { name: 'Find session' })
  await trigger.focus()
  await trigger.press('Control+k')
  const query = search.getByRole('combobox', { name: 'Search sessions' })
  await expect(query).toBeFocused()
  await query.fill('absent')
  await expect(search.getByRole('status')).toHaveText('No matching sessions.')
  await query.fill('session')
  await expect(search.getByRole('option')).toHaveCount(3)
  await query.press('ArrowDown')
  const title = await search.getByRole('option', { selected: true }).locator('strong').innerText()
  await query.press('Enter')
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Options for ' + title, exact: true }).click()
  await page.getByRole('menuitem', { name: 'Rename session' }).click()
  const dialog = page.getByRole('dialog', { name: 'Rename session' })
  const name = dialog.getByRole('textbox', { name: 'Session name' })
  await expect(name).toBeFocused()
  await name.fill('Renamed session')
  await name.press('Enter')
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('heading', { name: 'Renamed session' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('link', { name: 'Renamed session', exact: true })).toBeVisible()
  await trigger.click()
  await query.fill('Session 0')
  await query.press('Enter')
  await expect(composer).toHaveValue('Unsent work')
})

test('opens an individual run comparison and switches back to cumulative changes', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const runs = seed.runs.slice(0, 3)
  const event = seed.events[0]
  const patch = (file: string) =>
    `diff --git a/${file} b/${file}\n--- a/${file}\n+++ b/${file}\n@@ -1 +1 @@\n-old\n+updated`
  const events = [
    { ...event, id: 1, runId: runs[0].id, kind: 'diff', text: patch('old.txt') },
    { ...event, id: 2, runId: runs[1].id, kind: 'diff', text: patch('one.py') },
    { ...event, id: 3, runId: runs[1].id, kind: 'run_diff', text: '', detail: 'workspace' },
    { ...event, id: 4, runId: runs[2].id, kind: 'diff', text: patch('all.py') },
    { ...event, id: 5, runId: runs[2].id, kind: 'run_diff', text: '' },
  ].map((item) => ({ ...item, repository: 'example/xi' }))
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs, events },
  )
  await page.goto('/sessions/long')
  await expect(page.getByRole('button', { name: 'View run changes' })).toHaveCount(2)
  await page.getByRole('button', { name: 'View run changes' }).first().click()
  await expect(page.getByRole('button', { name: 'Close session details' })).toBeFocused()
  const scope = page.getByRole('combobox', { name: 'Change comparison' })
  await expect(scope).toContainText('Run 2')
  await expect(page.locator('.file-diff summary')).toContainText('one.py')
  await scope.click()
  await page.getByRole('option', { name: /Run 3/ }).click()
  await expect(page.getByText('No changes.', { exact: true })).toBeVisible()
  await page.getByRole('tab', { name: 'Usage', exact: true }).click()
  await page.getByRole('tab', { name: 'Changes', exact: true }).click()
  await expect(scope).toContainText('Run 3')
  await scope.click()
  await page.getByRole('option', { name: 'Workspace since session start' }).click()
  await expect(scope).toContainText('Workspace since session start')
  await expect(page.locator('.file-diff summary')).toContainText('all.py')
})

test('copies Markdown, code and the full file patch without including controls', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], {
    origin: 'http://localhost:5173',
  })
  const seed = history().at(-1)!
  const run = { ...seed.runs[0], prompt: 'Please **review**.' }
  const code = '  print("hi")\n\n  return 1\n'
  const answer = 'Updated the parser.\n\n```python\n' + code + '```'
  const patch =
    'diff --git a/code.py b/code.py\n--- a/code.py\n+++ b/code.py\n@@ -0,0 +1,240 @@\n' +
    Array.from({ length: 240 }, (_, i) => '+line ' + (i + 1)).join('\n') +
    '\n'
  const events = [
    { ...seed.events[0], kind: 'completed', text: answer },
    { ...seed.events[0], id: 2, kind: 'diff', text: patch, repository: 'example/xi' },
  ]
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs: [run], events },
  )
  await page.goto('/sessions/long')
  const copy = async (name: string, expected: string) => {
    await page.getByRole('button', { name, exact: true }).click()
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(expected)
  }
  await copy('Copy instruction', run.prompt)
  await copy('Copy code', code)
  await copy('Copy answer as Markdown', answer)
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  const file = page.locator('.file-diff')
  await expect(file.getByText('+line 240', { exact: true })).toHaveCount(0)
  await copy('Copy patch for code.py', patch)
  await expect(file.locator('pre')).toBeVisible()
})

test('offers selected source and restores focus when clipboard access is blocked', async ({
  page,
}) => {
  const seed = history().at(-1)!
  await page.setViewportSize({ width: 360, height: 700 })
  await page.addInitScript(
    (item) => {
      localStorage.setItem('xi.mock.sessions', JSON.stringify([item]))
      Object.defineProperty(navigator, 'clipboard', {
        value: { writeText: () => Promise.reject(new Error('Unavailable')) },
      })
    },
    { ...seed, runs: seed.runs.slice(0, 1), events: seed.events.slice(0, 1) },
  )
  await page.goto('/sessions/long')
  const copy = page.getByRole('button', { name: 'Copy instruction', exact: true })
  await copy.click()
  const dialog = page.getByRole('dialog', { name: 'Copy manually' })
  const field = dialog.getByRole('textbox', { name: 'Text to copy' })
  await expect(field).toBeFocused()
  expect(
    await field.evaluate((node: HTMLTextAreaElement) =>
      node.value.substring(node.selectionStart, node.selectionEnd),
    ),
  ).toBe(seed.runs[0].prompt)
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(copy).toBeFocused()
})

test('opens a long conversation at the latest run and preserves the reader when prepending history', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const runs = Array.from({ length: 121 }, (_, i) => ({
    ...seed.runs[0],
    id: 'r' + i,
    prompt: 'Task ' + i,
  }))
  const events = runs.map((run, i) => ({ ...seed.events[0], id: i + 1, runId: run.id }))
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs, events },
  )
  await page.goto('/sessions/long')
  const panel = page.getByRole('region', { name: 'Conversation' })
  await expect(panel.getByText('Task 120', { exact: true })).toBeInViewport()
  expect(await panel.getByRole('article').count()).toBeLessThan(20)
  const first = panel.getByRole('article', { name: 'Run 72', exact: true })
  await panel.evaluate((node) => {
    node.scrollTop = 0
  })
  await expect(panel.getByRole('button', { name: 'Show earlier runs' })).toBeAttached()
  await expect(first).toBeInViewport()
  expect(await panel.getByRole('article').count()).toBeLessThan(20)
  await expect(page.getByRole('button', { name: 'Jump to latest' })).toBeVisible()
  const older = panel.getByRole('button', { name: 'Show earlier runs' })
  // Keyboard users can activate the control without a pointer or a wheel.
  await older.focus()
  await page.keyboard.press('Enter')
  await expect(panel.getByRole('article', { name: 'Run 21', exact: true })).toBeFocused()
  await expect(panel.getByText('Task 20', { exact: true })).toBeInViewport()
  await page.getByRole('button', { name: 'Jump to latest' }).click()
  await expect(panel.getByText('Task 120', { exact: true })).toBeInViewport()
})

test('restores an expanded tool disclosure after its run leaves the rendered window', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const runs = Array.from({ length: 80 }, (_, index) => ({
    ...seed.runs[0],
    id: 'r' + index,
    prompt: 'Task ' + index,
  }))
  const events = [
    ...runs.map((run, index) => ({ ...seed.events[0], id: index + 1, runId: run.id })),
    {
      ...seed.events[0],
      id: 81,
      runId: 'r79',
      kind: 'tool_call',
      text: 'shell',
      detail: '{"command":"Read saved output"}',
    },
  ]
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs, events },
  )
  await page.goto('/sessions/long')
  const panel = page.getByRole('region', { name: 'Conversation' })
  const latest = panel.getByRole('article', { name: 'Run 80', exact: true })
  await latest.locator('[data-slot="run-activity"] > summary').click()
  const disclosure = latest
    .locator('[data-slot="activity-row"]')
    .filter({ hasText: 'Tool call · shell' })
  await disclosure.locator('summary').click()
  await expect(disclosure.getByText('Read saved output')).toBeVisible()
  await page.getByRole('textbox', { name: 'Instruction' }).focus()
  await panel.evaluate((node) => {
    node.scrollTop = node.scrollHeight / 2
  })
  await expect(latest).toHaveCount(0)
  await page.getByRole('button', { name: 'Jump to latest' }).click()
  await expect(disclosure.getByText('Read saved output')).toBeInViewport()
  await disclosure.locator('summary').click()
  await expect(disclosure.getByText('Read saved output')).toHaveCount(0)
})

test('finds an unmounted answer and returns to the latest run without losing the draft', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const runs = Array.from({ length: 350 }, (_, i) => ({
    ...seed.runs[0],
    id: 'r' + i,
    prompt: 'Task ' + i,
  }))
  const events = runs.map((run, i) => ({
    ...seed.events[0],
    id: i + 1,
    runId: run.id,
    text:
      i === 5
        ? Array.from({ length: 300 }, (_, n) =>
            n === 295 ? 'Original **migration** [decision](https://example.com)' : 'Paragraph ' + n,
          ).join('\n\n')
        : 'Result ' + i,
  }))
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs, events },
  )
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/sessions/long')
  const composer = page.getByRole('textbox', { name: 'Instruction' })
  await composer.fill('Unsent question')
  await expect(page.getByText('Original migration decision')).toHaveCount(0)
  await page.getByRole('button', { name: 'Find message' }).click()
  const search = page.getByRole('searchbox', { name: 'Search this conversation' })
  await expect(search).toBeFocused()
  await search.fill('missing phrase')
  await expect(page.getByText('No matching messages.')).toBeVisible()
  await search.fill('MIGRATION DECISION')
  await search.press('Enter')
  await expect(page.locator('#event-6 a')).toBeInViewport()
  await expect
    .poll(() =>
      page.evaluate(() =>
        [...CSS.highlights.values()].some((highlight) =>
          [...highlight].some((range) => range.toString() === 'migration decision'),
        ),
      ),
    )
    .toBe(true)
  await expect(page.locator('#event-6')).toBeFocused()
  expect(await page.getByRole('article').count()).toBeLessThan(20)
  await page.getByRole('button', { name: 'Jump to latest' }).click()
  await expect(page.getByText('Task 349', { exact: true })).toBeInViewport()
  await expect(composer).toHaveValue('Unsent question')
})

test('reveals the match inside a scrollable syntax-highlighted code block', async ({ page }) => {
  const seed = history().at(-1)!
  const lines = Array.from({ length: 200 }, (_, i) =>
    i === 190 ? 'const needle = 42' : 'const x = 1',
  )
  const event = { ...seed.events[0], text: '```js\n' + lines.join('\n') + '\n```' }
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs: [seed.runs[0]], events: [event] },
  )
  await page.goto('/sessions/long')
  await page.getByRole('button', { name: 'Find message' }).click()
  await page.getByRole('searchbox').fill('NEEDLE = 42')
  await page.getByRole('searchbox').press('Enter')
  await expect
    .poll(() =>
      page.evaluate(() => {
        const range = [...CSS.highlights.values()]
          .flatMap((highlight) => [...highlight])
          .find((hit) => hit.toString() === 'needle = 42')
        if (!(range instanceof Range)) return false
        const pre = range.startContainer.parentElement?.closest('pre')
        if (!pre || !pre.querySelector('.hljs-number')) return false
        const bounds = range.getBoundingClientRect(),
          box = pre.getBoundingClientRect()
        return pre.scrollTop > 0 && bounds.top >= box.top && bounds.bottom <= box.bottom
      }),
    )
    .toBe(true)
})

test('finds a line past the displayed diff and restores the previous reading position', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const body = Array.from({ length: 4500 }, (_, i) =>
    i === 4 || i === 4498 ? '+const target = 42' : '+const value = ' + i,
  )
  const patch = [
    'diff --git a/demo.js b/demo.js',
    '--- a/demo.js',
    '+++ b/demo.js',
    '@@ -0,0 +1,4500 @@',
    ...body,
  ].join('\n')
  const entry = { ...seed.events[0], kind: 'diff', repository: 'example/xi', text: patch }
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, events: [entry] },
  )
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/sessions/long')
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  const pane = page.getByLabel('Diff for demo.js')
  const input = page.getByRole('searchbox', { name: 'Find a line in demo.js' })
  await expect(pane.getByText('+const value = 4499', { exact: true })).toHaveCount(0)
  await pane.evaluate((element) => {
    element.scrollTop = 350
  })
  await input.fill('TARGET = 42')
  const status = page.getByText('1 of 2 · patch line 9')
  await expect(status).toBeVisible()
  await input.press('Enter')
  await expect(page.getByText('2 of 2 · patch line 4503')).toBeVisible()
  await expect(pane.locator('.add[data-selected]')).toHaveText('+const target = 42')
  await expect(pane.getByText('+const value = 4499', { exact: true })).toBeVisible()
  await expect
    .poll(() =>
      page.evaluate(() => {
        const range = [...CSS.highlights.values()]
          .flatMap((highlight) => [...highlight])
          .find((hit) => hit.toString() === 'target = 42')
        if (!(range instanceof Range)) return false
        const bounds = range.getBoundingClientRect(),
          box = range.startContainer.parentElement!.closest('pre')!.getBoundingClientRect()
        return bounds.top >= box.top && bounds.bottom <= box.bottom
      }),
    )
    .toBe(true)
  await input.press('Shift+Enter')
  await expect(status).toBeVisible()
  await input.fill('no-such-change')
  await expect(page.getByText('No matching lines')).toBeVisible()
  await input.fill('')
  await expect.poll(() => pane.evaluate((element) => element.scrollTop)).toBe(350)
  await expect(page.getByRole('button', { name: 'Show more lines' })).toBeVisible()
})

test('restores an older environment draft with its explicit host list', async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem(
      'xi.environment-drafts',
      JSON.stringify({
        version: 0,
        state: {
          drafts: {
            new: {
              name: 'Saved draft',
              image: 'python:3.11',
              repositories: 'example/tools',
              repositoryPolicy: '[repositories."example/tools"]\nread = "deny"',
              httpsHosts: 'mirror.example.org',
            },
          },
        },
      }),
    )
  })
  await page.goto('/environments')
  await page.getByRole('button', { name: 'New environment · Draft' }).click()
  await expect(page.getByLabel('Environment name')).toHaveValue('Saved draft')
  await expect(page.getByLabel('Environment policy (TOML)')).toHaveValue(/read = "deny"/)
  await expect(page.getByText(/VM HTTPS hosts:/)).toHaveText('VM HTTPS hosts: mirror.example.org')
})

test('releases distant history and can return to the latest run on a narrow screen', async ({
  page,
}) => {
  const seed = history().at(-1)!
  const runs = Array.from({ length: 231 }, (_, i) => ({
    ...seed.runs[0],
    id: 'window-' + i,
    prompt: 'Window task ' + i,
  }))
  const events = runs.map((run, i) => ({ ...seed.events[0], id: i + 1, runId: run.id }))
  await page.setViewportSize({ width: 390, height: 780 })
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    { ...seed, runs, events },
  )
  await page.goto('/sessions/long')
  const panel = page.getByRole('region', { name: 'Conversation' })
  await expect(panel.getByText('Window task 230', { exact: true })).toBeInViewport()

  const earlier = panel.getByRole('button', { name: 'Show earlier runs' })
  for (const number of [181, 131, 81, 31]) {
    await earlier.focus()
    await page.keyboard.press('Enter')
    await expect(panel.getByRole('article', { name: 'Run ' + number, exact: true })).toBeFocused()
  }
  await expect(panel.getByRole('button', { name: 'Show later runs' })).toBeAttached()
  const composer = page.getByRole('textbox', { name: 'Instruction' })
  await composer.focus()
  const scrollTop = await panel.evaluate((node) => node.scrollTop)
  await composer.pressSequentially('A draft while reading history')
  await expect(composer).toHaveValue('A draft while reading history')
  expect(await panel.evaluate((node) => node.scrollTop)).toBe(scrollTop)

  await page.getByRole('button', { name: 'Jump to latest' }).click()
  await expect(panel.getByText('Window task 230', { exact: true })).toBeInViewport()
  await expect(composer).toHaveValue('A draft while reading history')
})

test('resizes the sessions sidebar by pointer or keyboard and restores the desktop preference', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto('/')
  const handle = page.getByRole('separator', {
    name: 'Resize sessions sidebar',
  })
  const sidebar = page.getByRole('complementary', { name: 'Sessions sidebar' })
  await expect(sidebar).toHaveCSS('width', '252px')
  const bounds = (await handle.boundingBox())!
  const x = bounds.x + bounds.width / 2
  await page.mouse.move(x, 100)
  await page.mouse.down()
  await page.mouse.move(x + 80, 100)
  await page.mouse.up()
  await expect(sidebar).toHaveCSS('width', '332px')
  await handle.press('ArrowLeft')
  await expect(sidebar).toHaveCSS('width', '316px')
  await page.reload()
  await expect(sidebar).toHaveCSS('width', '316px')
  await page.setViewportSize({ width: 700, height: 800 })
  await expect(handle).toHaveAttribute('aria-valuenow', '280')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Toggle sessions sidebar' }).click()
  await expect(sidebar).toHaveCSS('width', '300px')
  await expect(handle).toHaveCount(0)
  await page.setViewportSize({ width: 1280, height: 800 })
  await expect(sidebar).toHaveCSS('width', '316px')
})

test('resizes the details pane and restores the split when returning from a narrow screen', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.addInitScript(
    (item) => localStorage.setItem('xi.mock.sessions', JSON.stringify([item])),
    history().at(-1)!,
  )
  await page.goto('/sessions/long')
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  const pane = page.getByRole('complementary', { name: 'Session details' })
  const splitter = page.getByRole('separator', { name: 'Resize session details' })
  const detailsWidth = async () => (await pane.boundingBox())!.width
  const original = await detailsWidth()
  const bounds = (await splitter.boundingBox())!
  const x = bounds.x + bounds.width / 2
  const y = bounds.y + bounds.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x - 72, y, { steps: 3 })
  await page.mouse.up()
  await expect.poll(detailsWidth).toBe(original + 72)
  await splitter.press('ArrowRight')
  const preferred = original + 56
  await expect.poll(detailsWidth).toBe(preferred)

  await page.setViewportSize({ width: 390, height: 844 })
  await expect(splitter).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Conversation' })).toBeHidden()
  await page.getByRole('tab', { name: 'Usage', exact: true }).click()
  await expect(page.getByRole('tabpanel', { name: 'Usage' })).toBeVisible()

  await page.setViewportSize({ width: 1440, height: 900 })
  await expect(splitter).toBeVisible()
  await expect.poll(detailsWidth).toBe(preferred)
  await expect(page.getByRole('region', { name: 'Conversation' })).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'Session details', exact: true }).click()
  await expect.poll(detailsWidth).toBe(preferred)
})
