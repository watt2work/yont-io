import { expect, test } from '@playwright/test'

for (const width of [1440, 320]) {
  for (const scenario of ['well', 'basin', 'route']) {
    test(`${scenario} evidence and decision at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      const errors: string[] = []
      page.on('pageerror', error => errors.push(error.message))
      page.on('request', request => {
        const path = new URL(request.url()).pathname
        if (path.startsWith('/sites/') || path.startsWith('/api/v1/santralpilot')) errors.push(path)
      })
      await page.goto('/santralpilot/' + scenario + '?lang=tr')
      const demo = page.locator('.decision-case')
      const result = demo.locator('[aria-live="polite"]')
      const choose = (name: string) => demo.getByRole('button', { name, exact: true }).click()
      await page.locator('.case-phases button').last().click()
      const fits = async () => expect(await demo.evaluate(el =>
        el.scrollWidth <= el.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
      await expect(demo).toContainText('Kurallı inceleme')
      await fits()
      if (scenario === 'well') {
        await expect(result).toContainText('114 / 119 t/h')
        await expect(result).toContainText('5 t/h')
        await choose('09.10')
        await expect(result).toContainText('119 / 119 t/h')
        await expect(demo).toContainText('09.20 · Saha notu')
      } else if (scenario === 'basin') {
        for (const [state, mw] of [['Teyit bekliyor',36],['Gecikti',36],['Zamanında döndü',44]] as const) {
          await choose(state)
          await expect(result.locator('strong').first()).toHaveText(mw + ' MW')
          await choose('Yetersiz')
          await expect(result.locator('strong').first()).toHaveText('36 MW')
          await choose('Uygun')
        }
      } else {
        await choose('02 · Viraj')
        await expect(demo).toContainText('4 Aralık')
        await choose('Ek ölçüm iste')
        await expect(result).toContainText('genişli')
        await choose('Alternatif güzergâhı incele')
        await expect(result).toContainText('alternatif')
      }
      await fits()
      await demo.locator('summary').click()
      await expect(demo.locator('details p')).toBeVisible()
      const toggle = page.locator('button[data-preference="language"]')
      await toggle.click()
      await expect(demo).toContainText('Rule-based review')
      await expect(result).toContainText(scenario === 'well' ? '119 / 119 t/h' : scenario === 'basin' ? '44 MW' : 'alternative')
      await fits()
      await expect(demo.locator('details p')).toBeVisible()
      await choose('Restart')
      await page.locator('.case-phases button').last().click()
      await expect(demo.locator('details p')).toBeHidden()
      await expect(result).toContainText(scenario === 'well' ? '114 / 119 t/h' : scenario === 'basin' ? '36 MW' : 'bend')
      expect(errors).toEqual([])
    })
  }
}

test('SantralPilot opens the case selector and preserves the language', async ({ page }) => {
  await page.goto('/santralpilot?lang=tr')
  await page.getByRole('link', { name: 'Etkileşimli vakalar' }).click()
  for (const id of ['well', 'basin', 'route']) {
    await page.locator('.decision-case nav a[href$="/' + id + '?lang=tr"]').click()
    await expect(page).toHaveURL(new RegExp('/' + id + '[?]lang=tr$'))
  }
})
