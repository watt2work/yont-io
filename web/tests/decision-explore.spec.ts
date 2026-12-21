import { expect, test } from '@playwright/test'

for (const [id, site, target, evidence] of [
  ['well', 'Jeotermal santral', 'Kuyu başı', '114 / 119 t/h'],
  ['basin', 'HES B', 'Bakım ünitesi', '36 MW'],
  ['route', 'Proje sahası', 'İç viraj', 'Genişlik bilinmiyor'],
]) {
  test(`${id} links the map, plant, twin and local review`, async ({ page }) => {
    await page.goto('/santralpilot/' + id + '?lang=tr')
    const app = page.locator('.decision-case')
    await expect(app.locator('.site-map')).toBeVisible()
    if (id === 'basin') {
      await app.locator('.site-map').getByRole('button', {name:'HES A'}).click()
      await expect(app.locator('.plant-info')).toContainText('24 MW')
      await app.getByRole('button', {name:'HES B',exact:true}).click()
    } else await app.locator('.site-map').getByRole('button', {name:site}).click()
    await expect(app.locator('.plant-info')).toContainText(site)
    const canvas = app.locator('.plant-scene canvas')
    await expect(canvas).toBeVisible({timeout:15000})
    await app.locator('.plant-scene').getByRole('button', {name:target,exact:true}).click()
    await expect(app.locator('.plant-info')).toContainText(target)
    await app.getByRole('button',{name:'Kanıtları incele',exact:true}).click()
    await expect(app.locator('aside')).toContainText(evidence)
    await expect(app.locator('.local-review')).toBeVisible()
    await app.getByRole('button',{name:'Yeniden başlat'}).click()
    await expect(app.locator('.site-map')).toBeVisible()
  })
}

test('the survey twin compares the desktop route with the observed wall at 320px', async ({page}) => {
  await page.setViewportSize({width:320,height:820})
  await page.goto('/santralpilot/route?lang=tr')
  await page.locator('.site-map button').click()
  const view = page.locator('.plant-scene')
  await expect(view.locator('canvas')).toBeVisible({timeout:15000})
  await view.locator('.pin').click()
  const early = view.getByRole('button',{name:'2 Aralık · Harita'})
  const actual = view.getByRole('button',{name:'4 Aralık · Saha'})
  await expect(actual).toHaveAttribute('aria-pressed','true')
  await early.click()
  await expect(early).toHaveAttribute('aria-pressed','true')
  await expect(page.locator('.plant-info')).toContainText('2 Aralık')
  await page.locator('button[data-preference="language"]').click()
  await expect(view.getByRole('button',{name:'2 December · Map'})).toHaveAttribute('aria-pressed','true')
  await view.getByRole('button',{name:'4 December · Field'}).click()
  await expect(page.locator('.plant-info')).toContainText('4 December')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true)
})
