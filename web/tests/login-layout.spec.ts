import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/session/providers', route => route.fulfill({
    json: { mode: 'pilot', methods: ['email', 'google'], synthetic: true },
  }))
  await page.route('**/api/v1/session', route => route.fulfill({ status: 401, json: {} }))
  await page.route('**/api/v1/session/email/start', route => route.fulfill({
    json: { status: 'sent', resend_after: 60 },
  }))
})

for (const [width, height] of [[1366, 768], [1024, 640], [390, 844], [360, 640], [320, 568], [844, 390], [640, 360]]) {
  test(`guest home fits in both themes at ${width} × ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await page.goto('/?lang=tr')
    const home = page.locator('.project-home')
    await expect(home.locator('.compact-login input')).toBeVisible()
    await expect(home.locator('.pilot-entry, .site-access')).toBeVisible()
    await expect(home.locator('.project-intro video, .intro-model img')).toBeVisible()
    for (const theme of ['light', 'dark']) {
      await page.locator('[data-preference="theme"]').click()
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
      await page.evaluate(() => document.fonts.ready)
      // The document and the sign-in panel scroll independently.
      for (const area of [page.locator('html'), home]) {
        expect(await area.evaluate(el => [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight])).toEqual([0, 0])
      }
      await expect(home.getByRole('link', { name: 'Google ile devam et' })).toBeInViewport({ ratio: 1 })
    }
  })
}

for (const [width, height] of [[1366, 768], [1280, 720], [1200, 784], [1024, 768], [390, 844], [320, 690]]) {
  test(`home sign-in uses the available width at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await page.goto('/?lang=tr')
    const panel = page.locator('.compact-login')
    const email = page.getByLabel('E-posta adresi')
    const sendCode = panel.getByRole('button', { name: 'Giriş kodu gönder' })
    const google = panel.getByRole('link', { name: 'Google ile devam et' })
    await expect(email).toBeVisible()
    await expect(email).not.toBeFocused()
    await expect(page.locator('#project-heading')).toBeInViewport()
    await page.evaluate(() => document.fonts.ready)
    const bounds = (await panel.boundingBox())!
    for (const control of [email, sendCode, google]) {
      const box = (await control.boundingBox())!
      expect(box.width).toBeGreaterThan(bounds.width * 0.9)
      expect(Math.abs(box.x + box.width / 2 - bounds.x - bounds.width / 2)).toBeLessThan(2)
    }
    if (width >= 1024) {
      const home = page.locator('.project-home')
      expect(await home.evaluate(el => el.scrollHeight - el.clientHeight)).toBe(0)
      await expect(google).toBeInViewport({ ratio: 1 })
    }
    await email.fill('operations.supervisor.with.a.long.address@facility.example')
    await sendCode.click()
    await expect(panel.getByLabel('Kodun 1. hanesi')).toBeFocused()
    await expect(panel.getByLabel('Kodun 8. hanesi')).toBeInViewport()
    await expect(panel.getByText('bir saat sonra yeniden deneyin')).toBeVisible()
    for (const container of [panel, page.locator('.project-home')]) {
      expect(await container.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
    }
    await panel.getByRole('button', { name: 'Farklı e-posta kullan' }).click()
    await expect(email).toBeFocused()
  })
}

test('a protected route keeps the two-column sign-in panel on desktop', async ({ page }) => {
  await page.goto('/reports?lang=en')
  const brand = page.locator('.lp-brand')
  const email = page.getByLabel('Email address')
  await expect(brand).toBeVisible()
  await expect(email).toBeFocused()
  const left = (await brand.boundingBox())!
  expect((await email.boundingBox())!.x).toBeGreaterThan(left.x + left.width)
})
