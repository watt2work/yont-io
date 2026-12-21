import { expect, test } from '@playwright/test'

const alarm = process.env.YONT_IO_C01_QA_ALARM
test.skip(!alarm, 'Requires the isolated C01 reviewed event fixture')
for (const [language, width] of [['en', 1440], ['tr', 320]] as const) {
  test('C01 case and field evidence ' + language, async ({ page, context }) => {
    const logged = await page.request.post('/api/v1/session/login', {
      data: { username: 'engineer', password: process.env.YONT_IO_C01_QA_PASSWORD },
    })
    expect(logged.ok()).toBeTruthy()
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/events?lang=' + language)
    await expect(page.locator('html')).toHaveAttribute('lang', language)
    const isEn = language === 'en'
    const row = page.locator('tr[data-alarm="' + alarm + '"]')
    await row.getByRole('button', { name: isEn ? /^Event analysis/ : /^Alarm analizi/ }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByRole('button', { name: isEn ? 'Open C01 bearing review' : 'C01 yatak incelemesini aç' }).click()
    await expect(dialog.getByText(isEn ? 'C01 bearing review' : 'C01 yatak incelemesi', { exact: true })).toBeVisible()
    await expect(dialog.getByLabel(isEn ? 'Reviewed queue' : 'Uzmanın seçtiği kuyruk')).toHaveValue('engineering')
    const handoff = dialog.getByRole('region', { name: isEn ? 'Case handoff' : 'Vaka devri' })
    await expect(handoff.getByText(isEn ? /Primary review queue.*Engineering.*Expert decision/ : /Birincil inceleme kuyruğu.*Mühendislik.*Uzman kararı/)).toBeVisible()
    await expect(handoff.getByText(isEn ? /Verify calibration records.*r1.*r6/ : /Kalibrasyon kayıtlarını doğrula.*r1.*r6/)).toBeVisible()
    await dialog.getByRole('button', { name: isEn ? 'Read field references' : 'Saha kaynaklarını oku' }).click()
    await expect(dialog.getByText(isEn ? /Thermocouple T4 read/ : /Aynı peddeki T4/)).toBeVisible()
    const reason = dialog.getByLabel(isEn ? 'Reason for the decision' : 'Kararın gerekçesi')
    await reason.fill('C01 review in progress')
    if (process.env.YONT_IO_C01_QA_MODEL) {
      await dialog.getByLabel(isEn ? 'Reviewed queue' : 'Uzmanın seçtiği kuyruk').selectOption('routine')
      const responded = page.waitForResponse(r => r.url().includes('/advisory?language=') && r.request().method() === 'POST')
      await dialog.getByRole('button', { name: isEn ? 'Request shadow recommendation' : 'Gölge değerlendirme iste' }).click()
      expect((await responded).ok()).toBeTruthy()
      await expect(handoff.getByText(isEn ? /Model recommendation.*Engineering/ : /Model önerisi.*Mühendislik/)).toBeVisible()
      await expect(reason).toHaveValue('C01 review in progress')
      await expect(dialog.getByLabel(isEn ? 'Reviewed queue' : 'Uzmanın seçtiği kuyruk')).toHaveValue('routine')
      expect(await handoff.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    }
    const companion = await context.newPage()
    await companion.goto('/events?lang=' + (isEn ? 'tr' : 'en'))
    await expect(dialog.getByLabel(isEn ? 'Kararın gerekçesi' : 'Reason for the decision')).toHaveValue('C01 review in progress')
    await expect(dialog.getByText(isEn ? /Aynı peddeki T4/ : /Thermocouple T4 read/)).toBeVisible()
    await companion.close()
    await expect(page.locator('html')).toHaveAttribute('lang', isEn ? 'tr' : 'en')
  })
}
