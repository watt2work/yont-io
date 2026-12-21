import { expect, test, type Page } from '@playwright/test'

async function showLogin(page: Page, path = '/') {
  await page.route('**/api/v1/session/providers', route => route.fulfill({ json: { mode: 'pilot' } }))
  await page.route('**/api/v1/session', route => route.fulfill({ status: 401, json: {} }))
  await page.goto(path)
  await expect(page.getByRole('switch')).toHaveCount(2)
}

test.use({ locale: 'tr-TR', colorScheme: 'light' })

for (const requested of ['tr', 'en'] as const) {
  test(`the Watt2Work lang=${requested} link sets the interface and respects a later choice`, async ({ page }) => {
    const other = requested === 'en' ? 'tr' : 'en'
    const headings = { en: 'Sign in to the operations portal', tr: 'Operasyon portalına giriş' }
    await showLogin(page)
    await page.evaluate(saved => localStorage.setItem('yont-io.language', saved), other)
    await page.goto('/?source=watt2work&lang=' + requested + '#login')
    await expect(page.locator('html')).toHaveAttribute('lang', requested)
    await expect(page.getByRole('heading', { name: headings[requested] })).toBeVisible()
    expect(await page.evaluate(() => localStorage.getItem('yont-io.language'))).toBe(requested)

    await page.locator('[data-preference="language"]').click()
    await expect(page).toHaveURL('/?source=watt2work&lang=' + other + '#login')
    await page.reload()
    await expect(page.getByRole('heading', { name: headings[other] })).toBeVisible()
    await page.goto('/?lang=unknown')
    await expect(page.locator('html')).toHaveAttribute('lang', other)
  })
}

test('starts in dark English and retains independent choices across tabs and reloads', async ({ page, context }) => {
  await showLogin(page)
  const root = page.locator('html')
  await expect(root).toHaveAttribute('lang', 'en')
  await expect(root).toHaveAttribute('data-theme', 'dark')
  await expect(page.getByRole('heading', { name: 'Sign in to the operations portal' })).toBeVisible()
  const theme = page.getByRole('switch', { name: 'Light theme' })
  await theme.focus()
  await page.keyboard.press('Space')
  await expect(root).toHaveAttribute('lang', 'en')
  await expect(theme).toBeChecked()
  await page.getByLabel('Username').fill('draft')
  await page.getByRole('switch', { name: 'Turkish interface' }).press('Enter')
  await expect(page.getByLabel('Kullanıcı adı')).toHaveValue('draft')
  await expect(root).toHaveAttribute('lang', 'tr')
  await expect(root).toHaveAttribute('data-theme', 'light')
  await page.reload()
  await expect(page.getByRole('switch', { name: 'Açık tema' })).toBeChecked()
  const other = await context.newPage()
  await showLogin(other)
  await expect(other.locator('html')).toHaveAttribute('lang', 'tr')
  await other.getByRole('switch', { name: 'Açık tema' }).click()
  await expect(root).toHaveAttribute('data-theme', 'dark')
  await expect(page.getByRole('heading', { name: 'Operasyon portalına giriş' })).toBeVisible()
  await other.close()
})

test('unsupported preferences and unavailable storage use the defaults', async ({ page, context }) => {
  await page.addInitScript(() => {
    localStorage.setItem('yont-io.theme', 'other')
    localStorage.setItem('yont-io.language', 'xx')
  })
  await showLogin(page)
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  const privatePage = await context.newPage()
  await privatePage.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('Unavailable', 'SecurityError') } })
  })
  await showLogin(privatePage)
  await privatePage.getByRole('switch', { name: 'Turkish interface' }).click()
  await privatePage.getByRole('switch', { name: 'Açık tema' }).click()
  await expect(privatePage.locator('html')).toHaveAttribute('data-theme', 'light')
  await expect(privatePage.getByLabel('Kullanıcı adı')).toBeVisible()
  await privatePage.goto('/?lang=tr')
  await expect(privatePage.getByLabel('Kullanıcı adı')).toBeVisible()
})

test('both palettes meet the text, focus, control and chart contrast thresholds', async ({ page }) => {
  await showLogin(page)
  for (const theme of ['dark', 'light']) {
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    await expect(page.locator('button.primary')).toHaveCSS('background-color', 'rgb(59, 130, 246)')
    const ratios = await page.evaluate(() => {
      const styles = getComputedStyle(document.documentElement)
      const luminance = (name: string) => {
        const hex = styles.getPropertyValue('--' + name).trim().slice(1)
        const [r, g, b] = (hex.match(/../g) || []).map(pair => {
          const c = parseInt(pair, 16) / 255
          return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
        })
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
      }
      const contrast = (fg: string, bg: string) => {
        const [a,b] = [luminance(fg), luminance(bg)].sort((x,y) => y-x)
        return (a + 0.05) / (b + 0.05)
      }
      const surfaces = ['bg', 'sidebar', 'panel', 'surface', 'hover', 'tint']
      return {
        text: Math.min(...surfaces.flatMap(bg => ['text','dim','accent'].map(fg => contrast(fg, bg))),
          contrast('on-action', 'action'), contrast('on-action', 'action-hover'),
          contrast('danger', 'error-bg'), contrast('amber', 'warn-bg')),
        control: Math.min(...['panel','surface','sidebar','hover'].map(bg => contrast('control-line', bg))),
        focus: Math.min(...surfaces.map(bg => contrast('focus', bg))),
        chart: Math.min(...['series-blue','series-green','amber','violet','rose','cyan'].map(fg => contrast(fg, 'panel'))),
      }
    })
    expect(ratios.text).toBeGreaterThanOrEqual(4.5)
    for (const ratio of [ratios.control, ratios.focus, ratios.chart]) expect(ratio).toBeGreaterThanOrEqual(3)
    if (theme === 'dark') await page.getByRole('switch', { name: 'Light theme' }).click()
  }
})
