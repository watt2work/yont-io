import { expect, test, type Page } from '@playwright/test'
import edition from '../edition.json' with { type: 'json' }

const source = 'https://github.com/watt2work/yont-io'
const capture = process.env.YONT_IO_E2E_CAPTURE
const password = process.env.YONT_IO_ENGINEER_PASSWORD

async function checkHeader(page: Page) {
  const header = page.locator('header.portal-nav')
  const link = header.getByRole('link', { name: /GitHub/ })
  await expect(link).toBeInViewport({ ratio: 1 })
  await expect(link).toHaveAttribute('href', source)
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  await expect(link).toHaveAttribute('target', '_blank')
  expect(await header.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
  const overlap = await link.evaluate(el => {
    const box = el.getBoundingClientRect()
    return !el.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2))
  })
  expect(overlap).toBe(false)
}

for (const [width, height, lang] of [[1440, 900, 'tr'], [390, 844, 'en'], [320, 680, 'tr']] as const) {
  test(`site and demo navigation at ${width} in ${lang}`, async ({ page }) => {
    const errors: string[] = []
    const outside: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => {
      if (message.type() === 'error' && !message.text().includes('status of 401')) errors.push(message.text())
    })
    page.on('request', request => {
      if (/^https?:/.test(request.url()) && new URL(request.url()).origin !== new URL(page.url()).origin &&
        request.resourceType() !== 'document') outside.push(request.url())
    })
    await page.setViewportSize({ width, height })
    await page.goto('/?lang=' + lang)
    await expect(page).toHaveTitle(/yont.io by watt2work/)
    await expect(page.locator('.project-intro')).toBeVisible()
    await expect(page.locator('vite-error-overlay')).toHaveCount(0)
    await expect(page.locator('.nav-brand .brand-credit')).toHaveText('by watt2work')
    await expect(page.locator('.nav-brand .brand-credit')).toBeInViewport()
    await page.evaluate(() => document.fonts.ready)
    await checkHeader(page)
    expect(await page.locator('.guest-main').evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
    if (edition.demo) {
      await expect(page.locator('.project-intro video')).toBeVisible()
      await expect(page.locator('.intro-model')).toHaveCount(0)
    } else {
      await expect(page.locator('.intro-model img')).not.toHaveJSProperty('naturalWidth', 0)
      await expect(page.locator('.project-home video')).toHaveCount(0)
    }
    if (capture) await page.screenshot({ path: capture + '/guest-' + width + '.png', animations: 'disabled' })
    if (edition.demo) {
      await expect(page.locator('.intro-description')).toContainText(/sentetik|synthetic/)
      await page.locator('.intro-start').click()
      await expect(page.locator('.decision-case')).toBeVisible()
      await checkHeader(page)
    } else {
      await expect(page.locator('.intro-start')).toHaveAttribute('href', source + (lang === 'tr' ? '/blob/main/README.tr.md' : '#get-started'))
      await expect(page.locator('.intro-model')).toHaveAttribute('href', 'https://yont.io/santralpilot/basin?lang=' + lang)
      await expect(page.locator('.pilot-entry')).toHaveCount(0)
      await page.locator('.site-access button').click()
      const draft = page.getByRole('dialog').locator('a[href^="mailto:"]')
      await expect(draft).toBeVisible()
      const href = decodeURIComponent((await draft.getAttribute('href'))!)
      expect(href).toContain('mailto:hello@watt2work.com?subject=SantralPilot AI')
      expect(href).not.toMatch(/127\.0\.0\.1|site_id|equipment|engineer/)
      await page.keyboard.press('Escape')
      await expect(page.getByRole('dialog')).toHaveCount(0)
      expect(outside).toEqual([])
      await page.goto('/santralpilot/basin?lang=' + lang)
      await expect(page.locator('.site-access')).toBeVisible()
      await expect(page.locator('.decision-case')).toHaveCount(0)
    }
    expect(errors).toEqual([])
  })
}

test('the authenticated navigation links to the public source', async ({ page }) => {
  test.skip(!password, 'Requires an isolated installation with a pilot login.')
  await page.goto('/?lang=tr')
  await page.getByLabel('Kullanıcı adı').fill('engineer')
  await page.getByLabel('Parola', { exact: true }).fill(password!)
  await page.getByRole('button', { name: 'Giriş yap', exact: true }).click()
  await expect(page.locator('.avatar')).toBeVisible()
  await checkHeader(page)
  if (!edition.demo) {
    await expect(page.locator('.empty-workspace')).toContainText('Henüz bir tesis tanımlanmadı.')
    await expect(page.locator('.atlas-portal, .pilot-entry, #app-sidebar')).toHaveCount(0)
    await expect(page.locator('.nav-brand .brand-credit')).toBeInViewport()
    await page.locator('.site-access button').click()
    await expect(page.getByRole('dialog')).toContainText('hello@watt2work.com')
    await page.keyboard.press('Escape')
  }
  if (capture) await page.screenshot({ path: capture + '/signed.png', animations: 'disabled' })
  await page.setViewportSize({ width: 320, height: 680 })
  await checkHeader(page)
  await expect(page.locator('.nav-brand .brand-credit')).toBeInViewport()
  if (capture) await page.screenshot({ path: capture + '/signed-320.png', animations: 'disabled' })
  await page.getByRole('switch', { name: 'Türkçe arayüz' }).click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await checkHeader(page)
})
