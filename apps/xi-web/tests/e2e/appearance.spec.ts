import { expect, test } from '@playwright/test'

test('keeps button geometry stable and animates the focus spectrum', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  const header = page.locator('[data-slot="topbar"]')
  const headerPosition = () =>
    header.evaluate((element) => getComputedStyle(element, '::after').backgroundPosition)
  const position = await headerPosition()
  await expect.poll(headerPosition).not.toBe(position)

  const button = page.getByRole('button', { name: 'New session' })
  await button.hover()
  const bounds = await button.boundingBox()
  await page.mouse.down()
  await button.evaluate(async (element) => {
    await Promise.allSettled(
      element
        .getAnimations()
        .filter((animation) => animation.effect?.getTiming().iterations !== Infinity)
        .map((animation) => animation.finished),
    )
  })
  expect(await button.boundingBox()).toEqual(bounds)
  await page.mouse.up()

  await page.getByRole('combobox', { name: 'Environment', exact: true }).click()
  await page.getByRole('option', { name: 'Example workspace', exact: true }).click()
  await page.getByLabel('Session name').fill('Appearance')
  await page.getByRole('button', { name: 'Create session', exact: true }).click()

  const input = page.getByRole('textbox', { name: 'Instruction' })
  const composer = page.locator('.composer')
  const spectrum = (property: string) =>
    composer.evaluate(
      (element, name) => getComputedStyle(element, '::after').getPropertyValue(name),
      property,
    )
  await input.focus()
  await expect.poll(() => spectrum('opacity')).toBe('1')
  const gradient = await spectrum('background-image')
  await expect.poll(() => spectrum('background-image')).not.toBe(gradient)
  await input.blur()
  await expect.poll(() => spectrum('opacity')).toBe('0')
  await expect.poll(() => spectrum('animation-play-state')).toBe('paused')

  await page.emulateMedia({ forcedColors: 'active' })
  await input.focus()
  await expect
    .poll(() =>
      composer.evaluate((element) => {
        const style = getComputedStyle(element)
        return style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0
      }),
    )
    .toBe(true)
})
