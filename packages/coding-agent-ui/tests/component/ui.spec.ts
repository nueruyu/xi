import { expect, test } from '@playwright/test'

test('diff search navigates literal matches and restores paged output', async ({ page }) => {
  await page.goto('/tests/component/index.html?case=diff')
  const search = page.getByRole('searchbox', { name: 'Find a line in sample.txt' })
  const diff = page.getByLabel('Diff for sample.txt')
  const more = page.getByRole('button', { name: 'Show more lines' })
  await expect(diff).toContainText('needle one')
  await expect(diff).not.toContainText('needle two')
  await search.fill('needle')
  await expect(page.getByText(/1 of 2/)).toBeVisible()
  await page.getByRole('button', { name: 'Next matching line' }).click()
  await expect(page.getByText(/2 of 2/)).toBeVisible()
  await expect(diff).toContainText('needle two')
  await search.press('Shift+Enter')
  await expect(page.getByText(/1 of 2/)).toBeVisible()
  await search.fill('no-such-line')
  await expect(page.getByText('No matching lines')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Next matching line' })).toBeDisabled()
  await search.fill('')
  await expect(diff).not.toContainText('needle two')
  await more.click()
  await expect(diff).toContainText('needle two')
})

test('resize handle supports bounded keyboard and pointer resizing', async ({ page }) => {
  await page.goto('/tests/component/index.html?case=resize')
  const handle = page.getByRole('separator', { name: 'Resize details' })
  await expect(handle).toHaveAttribute('aria-valuenow', '300')
  await handle.press('ArrowLeft')
  await expect(page.getByText('Committed width: 316')).toBeVisible()
  await handle.press('Home')
  await expect(handle).toHaveAttribute('aria-valuenow', '200')
  await handle.press('End')
  await expect(handle).toHaveAttribute('aria-valuenow', '400')
  await handle.press('ArrowLeft')
  await expect(handle).toHaveAttribute('aria-valuenow', '400')

  const bounds = await handle.boundingBox()
  if (!bounds) throw new Error('Resize handle is not visible')
  const x = bounds.x + bounds.width / 2
  const y = bounds.y + bounds.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 50, y)
  await expect(handle).toHaveAttribute('aria-valuenow', '350')
  await expect(page.getByText('Committed width: 400')).toBeVisible()
  await page.mouse.up()
  await expect(page.getByText('Committed width: 350')).toBeVisible()
})

test('tabbed pane keeps retained content and supports expand and close', async ({ page }) => {
  await page.goto('/tests/component/index.html?case=pane')
  const pane = page.getByRole('complementary', { name: 'Details' })
  const notes = page.getByRole('textbox', { name: 'Notes' })
  await expect(page.getByText('File changes')).toBeVisible()
  await pane.getByRole('tab', { name: 'Notes' }).click()
  await notes.fill('Keep this')
  await pane.getByRole('tab', { name: 'Changes' }).click()
  await expect(notes).toBeHidden()
  await pane.getByRole('tab', { name: 'Notes' }).click()
  await expect(notes).toHaveValue('Keep this')
  await pane.getByRole('button', { name: 'Expand details' }).click()
  await expect(pane.getByRole('button', { name: 'Restore split view' })).toBeVisible()
  await notes.press('Escape')
  await expect(pane).toBeHidden()
  await page.getByRole('button', { name: 'Open details' }).click()
  await expect(notes).toHaveValue('Keep this')
})

test('copy button sends the exact source and announces success', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async (text: string) => sessionStorage.setItem('copied-text', text),
      },
      configurable: true,
    })
  })
  await page.goto('/tests/component/index.html?case=copy')
  const copy = page.getByRole('button', { name: 'Copy result' })
  await copy.click()
  await expect(copy.getByRole('status')).toHaveText('Copied')
  expect(await page.evaluate(() => sessionStorage.getItem('copied-text'))).toBe('Result text')
})

test('copy failure opens a manual copy dialog and restores focus', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async () => {
          throw new Error('Clipboard unavailable')
        },
      },
      configurable: true,
    })
  })
  await page.goto('/tests/component/index.html?case=copy')
  const copy = page.getByRole('button', { name: 'Copy result' })
  await copy.click()
  const dialog = page.getByRole('dialog', { name: 'Copy manually' })
  const source = dialog.getByRole('textbox', { name: 'Text to copy' })
  await expect(source).toHaveValue('Result text')
  await expect(source).toBeFocused()
  await source.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(copy).toBeFocused()
})
