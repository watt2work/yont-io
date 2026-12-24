// Kaydırma çubuğu ve vurgu şeridi sözleşmesi: iç kaydırma alanları tek sistemi (src/ui/overlay-scrollbar.css) alır,
// menüde çubuk yalnız üzerine gelince görünür, içerik zıplamaz, yatay taşma yoktur ve sol kenarlık şeridi kalmaz.
//
//   YONT_IO_DEV_LOGIN=1 bir loopback sunucuda (scripts/e2e), sonra
//   YONT_IO_E2E_URL=http://127.0.0.1:<port> npm --prefix web run test:e2e -- scrollbars.spec.ts
//
// Tarayıcı klasik (yer kaplayan) kaydırma çubuğuyla açılır: süzülen çubuklarda genişlik 0 olur ve zıplama ölçülemez.
import { expect, type Page, test } from '@playwright/test'

test.use({
  launchOptions: {
    executablePath: process.env.YONT_IO_CHROME_PATH || undefined,
    ignoreDefaultArgs: ['--hide-scrollbars'],
    args: ['--disable-features=OverlayScrollbar', '--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  },
})

const routes = ['/', '/plants', '/explorer', '/dataport', '/trend', '/events', '/vision', '/artifacts', '/feedback', '/map', '/reports', '/admin/system']

async function signIn(page: Page, width = 1440, height = 900) {
  await page.context().addInitScript(() => {
    localStorage.setItem('yont-io.language', 'tr')
    localStorage.setItem('yont-io.sidebar', 'expanded')
  })
  await page.setViewportSize({ width, height })
  const login = await page.request.post('/api/v1/session/dev', { data: { email: 'scrollbars@operator.example' } })
  expect(login.ok(), 'dev login (YONT_IO_DEV_LOGIN=1 on a loopback server)').toBeTruthy()
}

async function open(page: Page, route: string) {
  await page.goto(route)
  await page.locator('h1, h2').first().waitFor({ state: 'visible', timeout: 15_000 }).catch(() => undefined)
  await page.waitForTimeout(1200)
}

for (const [width, height] of [[1440, 900], [1280, 800]] as const) {
  test(`no inner scroll area overflows sideways or skips the shared scrollbar style at ${width}px`, async ({ page }) => {
    test.setTimeout(120_000)
    await signIn(page, width, height)
    const problems: string[] = []
    for (const route of routes) {
      await open(page, route)
      const found = await page.evaluate(() => {
        const out: string[] = []
        const scrolling = (v: string) => v === 'auto' || v === 'scroll'
        for (const el of document.body.querySelectorAll('*')) {
          const style = getComputedStyle(el)
          const box = el.getBoundingClientRect()
          if (box.width < 1 || box.height < 1) continue
          const vertical = scrolling(style.overflowY)
          const horizontal = scrolling(style.overflowX)
          if (!vertical && !horizontal) continue
          const name = `${el.tagName.toLowerCase()}${typeof el.className === 'string' && el.className ? `.${el.className.trim().split(/\s+/)[0]}` : ''}`
          // Yalnız dikey kaydıran bir alan yatayda taşmamalı (menü, listeler, paneller).
          if (vertical && !horizontal && el.scrollWidth > el.clientWidth + 1) out.push(`sideways ${name} ${el.scrollWidth}>${el.clientWidth}`)
          // Her kaydırma alanı ince ve tema renkli çubuğu alır (bileşen başına özel çubuk yok).
          if (style.scrollbarWidth !== 'thin') out.push(`style ${name} scrollbar-width=${style.scrollbarWidth}`)
        }
        return out
      })
      for (const item of found) problems.push(`${route}: ${item}`)
    }
    expect(problems).toEqual([])
  })
}

test('menu: the scrollbar shows only on hover or focus and the layout does not jump', async ({ page }) => {
  await signIn(page, 1440, 900)
  await open(page, '/')
  const menu = page.locator('.sidebar-scroll')
  const firstLink = menu.locator('.sidebar-link').first()

  // Tall window: nothing to scroll. Short window: the menu scrolls. The links keep the same width and position.
  const roomy = await firstLink.boundingBox()
  await page.setViewportSize({ width: 1440, height: 380 })
  await page.waitForTimeout(300)
  expect(await menu.evaluate(el => el.scrollHeight > el.clientHeight)).toBe(true)
  const cramped = await firstLink.boundingBox()
  expect(cramped?.x).toBe(roomy?.x)
  expect(cramped?.width).toBe(roomy?.width)
  expect(await menu.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)

  // Hidden at rest, themed and thin on hover.
  await page.mouse.move(900, 200)
  const color = () => menu.evaluate(el => getComputedStyle(el).scrollbarColor)
  const rest = await color()
  expect(rest.replaceAll(' ', '')).toMatch(/^rgba\(0,0,0,0\)rgba\(0,0,0,0\)$/)
  await page.mouse.move(100, 200)
  const hover = await color()
  expect(hover).not.toBe(rest)
  expect(hover).not.toContain('rgba(0, 0, 0, 0) rgba(0, 0, 0, 0)')
  expect(await menu.evaluate(el => getComputedStyle(el).scrollbarWidth)).toBe('thin')

  // Keyboard: focus inside the menu shows the thumb as well, and focusing a link below the fold scrolls the menu to it
  // (native scrolling kept, focus ring not clipped).
  await page.mouse.move(900, 200)
  await firstLink.focus()
  expect(await color()).not.toBe(rest)
  const lastLink = menu.locator('.sidebar-link').last()
  await lastLink.focus()
  expect(await menu.evaluate(el => el.scrollTop)).toBeGreaterThan(0)
  const inside = await page.evaluate(() => {
    const menu = document.querySelector('.sidebar-scroll')?.getBoundingClientRect()
    const link = document.activeElement?.getBoundingClientRect()
    return !!menu && !!link && link.top >= menu.top && link.bottom <= menu.bottom
  })
  expect(inside).toBe(true)
})

test('menu: the page overlay thumb still serves the page and inner scrollers do not touch it', async ({ page }) => {
  await signIn(page, 1440, 900)
  await open(page, '/events')
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).scrollbarWidth)).toBe('none')
  expect(await page.locator('.overlay-scroll').count()).toBe(1)
})

test('reduced motion keeps the scrollbar rules free of animation', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await signIn(page)
  await open(page, '/')
  const motion = await page.locator('.sidebar-scroll').evaluate(el => getComputedStyle(el).transitionProperty + '|' + getComputedStyle(el).animationName)
  expect(motion).not.toMatch(/scrollbar/)
})

test('no accent stripe on one side: no box paints a lone left border or an inset left bar', async ({ page }) => {
  test.setTimeout(120_000)
  await signIn(page)
  const found: string[] = []
  for (const route of [...routes, '/santralpilot', '/santralpilot/basin', '/plants?site=hes-a&equipment=generator-1']) {
    await open(page, route)
    const list = await page.evaluate(() => {
      const out: string[] = []
      for (const el of document.body.querySelectorAll('*')) {
        const box = el.getBoundingClientRect()
        if (box.width < 1 || box.height < 1) continue
        const style = getComputedStyle(el)
        const left = Number.parseFloat(style.borderLeftWidth)
        const others = [style.borderTopWidth, style.borderRightWidth, style.borderBottomWidth].map(Number.parseFloat)
        const lone = left >= 2 && style.borderLeftStyle === 'solid' && others.some(width => width < left)
        // Hesaplanan değer "rgb(...) 3px 0px 0px 0px inset" biçimindedir: yalnız yatay kayması olan, bulanıklığı ve yayılması olmayan iç gölge.
        const bar = /\s[2-9]\d*px 0px 0px( 0px)? inset/.test(style.boxShadow)
        if (lone || bar) out.push(`${el.tagName.toLowerCase()}.${typeof el.className === 'string' ? el.className.trim().split(/\s+/)[0] : ''} left=${left}px shadow=${style.boxShadow}`)
      }
      return out
    })
    for (const item of list) found.push(`${route}: ${item}`)
  }
  expect(found).toEqual([])
})
