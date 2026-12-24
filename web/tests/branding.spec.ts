import { expect, test } from '@playwright/test'

test('starts on Watt blue while the session is loading', async ({ page }) => {
  let finish!: () => void
  const pending = new Promise<void>(resolve => { finish = resolve })
  await page.route('**/api/v1/session/providers', route => route.fulfill({ json: { mode: 'pilot' } }))
  await page.route('**/api/v1/session', async route => {
    await pending
    await route.fulfill({ status: 401, json: {} })
  })
  await page.goto('/', { waitUntil: 'domcontentloaded' })
  const startup = page.locator('.startup')
  try {
    await expect(startup.getByRole('status')).toBeVisible()
    await expect(startup.getByText('Your Own Neural Toolkit for Industrial Operations')).toBeVisible()
    await expect(startup).toHaveCSS('background-color', 'rgb(59, 130, 246)')
    await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute('content', /#3b82f6/i)
  } finally {
    finish()
  }
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible()
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute('content', /#123b76/i)
  await page.getByRole('switch', { name: 'Light theme' }).click()
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute('content', /#cfe0fb/i)
})

test('the login and navigation share the tab icon and keep the workspace name', async ({ page }) => {
  const product = 'Your Own Neural Toolkit for Industrial Operations'
  let signedIn = false
  await page.route('**/api/v1/session/providers', route => route.fulfill({ json: { mode: 'pilot' } }))
  await page.route('**/api/v1/session/login', route => {
    signedIn = true
    return route.fulfill({ json: {} })
  })
  await page.route('**/api/v1/session', route => signedIn
    ? route.fulfill({ json: { subject: 'operator', display_name: 'Operator', roles: [], sites: [],
        site_catalog: {}, enterprise: 'Watt2Work', preferences: { display_name: 'Test workspace' },
        equipment_ids: [], synthetic: true } })
    : route.fulfill({ status: 401, json: {} }))

  await page.route('**/api/v1/session/portal', route => route.fulfill({json:{database:'yont-io', revision:1, layout:{}}}))
  // The heartbeat starts with the session; an unmocked 401 would sign the test user out again.
  await page.route('**/api/v1/session/presence', route => route.fulfill({ json: { count: 1 } }))
  await page.goto('/')
  await expect(page).toHaveTitle('yont.io by watt2work · Your Own Neural Toolkit for Industrial Operations')
  const icon = await page.locator('link[rel="icon"][type="image/svg+xml"]').getAttribute('href')
  const brand = page.locator('.brand')
  await expect(brand).toHaveAccessibleName(/Your Own Neural Toolkit for Industrial Operations/)
  await expect(brand.locator('img')).toHaveAttribute('src', icon!)
  await expect(brand.locator('img')).not.toHaveJSProperty('naturalWidth', 0)
  await page.getByLabel('Username').fill('operator')
  await page.getByLabel('Password', { exact: true }).fill('test')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('link', { name: /yont.io overview/ })).toContainText(product)
  await expect(brand.locator('img')).toHaveAttribute('src', icon!)
  await page.getByRole('button', {name:/User menu/}).click()
  await expect(page.getByRole('dialog')).toContainText('Test workspace')
  await page.keyboard.press('Escape')

  await page.setViewportSize({ width: 320, height: 720 })
  await page.getByRole('switch', { name: 'Turkish interface' }).click()
  await page.getByRole('switch', { name: 'Açık tema' }).click()
  await page.getByRole('button', { name: 'Menü', exact:true }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await expect(page.getByRole('link', { name: /yont.io Genel bakış/ })).toBeVisible()
})

test('home-screen links deliver PNGs at their declared sizes', async ({ page }) => {
  await page.goto('/')
  const manifestURL = await page.locator('link[rel="manifest"]').getAttribute('href')
  const manifest = await (await page.request.get(manifestURL!)).json()
  expect(manifest.name).toContain('Your Own Neural Toolkit for Industrial Operations')
  expect(manifest.short_name).toBe('yont.io')
  expect(manifest.background_color.toUpperCase()).toBe('#3B82F6')
  const touch = page.locator('link[rel="apple-touch-icon"]')
  const icons = [...manifest.icons, { src: await touch.getAttribute('href'), sizes: await touch.getAttribute('sizes') }]
  expect(icons.map(icon => icon.sizes).sort()).toEqual(['180x180', '192x192', '512x512'])
  for (const icon of icons) {
    const size = await page.evaluate(async src => {
      const image = new Image()
      image.src = src
      await image.decode()
      return image.naturalWidth + 'x' + image.naturalHeight
    }, icon.src)
    expect(size).toBe(icon.sizes)
  }
})

for (const [lang, slogan, action] of [
  ['en', 'Shape your own AI', 'Installation guide'],
  ['tr', 'Kendi yapay zekânı şekillendir.', 'Kurulum kılavuzu'],
]) {
  test(`yont.io introduces the project and offers installation instructions in ${lang}`, async ({ page }) => {
    await page.goto('/?lang=' + lang)
    const intro = page.locator('.project-intro')
    await expect(intro.getByRole('heading')).toHaveText(slogan)
    if (lang === 'en') await expect(intro.locator('.expansion')).toHaveText('Your Own Neural Toolkit for Industrial Operations')
    await expect(intro.getByRole('link', { name: 'Apache 2.0' })).toHaveAttribute('href', '/licenses/index.html#' + lang)
    await expect(intro.getByRole('link', { name: /GitHub/ })).toHaveAttribute('href', 'https://github.com/watt2work/yont-io')
    await expect(intro.getByRole('link', { name: action })).toHaveAttribute('href', /^https:\/\/github.com\/watt2work\/yont-io/)
    await expect(page.locator('.pilot-entry')).toHaveCount(0)
  })
}
