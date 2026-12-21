// Sign-in (email code) and Deep Console flows, written against docs sozlesme.md.
//
// Run against the real backend with the new auth enabled:
//   YONT_IO_AUTH_METHODS=email  YONT_IO_DEV_LOGIN=1  YONT_IO_ADMIN_EMAIL_DOMAINS=operator.example
//   YONT_IO_E2E_MAIL_CODE_FILE=<path the fake mail sender appends "<email> <code>" lines to>
//   npm --prefix web run test:e2e -- login-console.spec.ts
// Against the dev mock (no backend): npx vite --config vite.mock.config.ts --port 5391, then
//   YONT_IO_E2E_URL=http://127.0.0.1:5391 YONT_IO_E2E_MOCK=1 npm --prefix web run test:e2e -- login-console.spec.ts
// (the mock accepts the fixed code 123456 for every address).
import { readFile } from 'node:fs/promises'
import { expect, type Page, test } from '@playwright/test'
import { useTurkish } from './shared-facilities'

const mock = process.env.YONT_IO_E2E_MOCK === '1'
const codeFile = process.env.YONT_IO_E2E_MAIL_CODE_FILE
const adminEmail = process.env.YONT_IO_E2E_ADMIN_EMAIL || 'e2e-admin@operator.example'
const userEmail = process.env.YONT_IO_E2E_USER_EMAIL || 'e2e-user@example.com'

async function codeFor(email: string) {
  if (mock) return '123456'
  if (!codeFile) throw new Error('Set YONT_IO_E2E_MAIL_CODE_FILE to the fake mail sender output')
  for (let attempt = 0; attempt < 20; attempt++) {
    const lines = (await readFile(codeFile, 'utf8').catch(() => '')).trim().split('\n').reverse()
    const line = lines.find(item => item.startsWith(email + ' '))
    if (line) return line.split(' ')[1] as string
    await new Promise(done => setTimeout(done, 250))
  }
  throw new Error('No sign-in code was sent to ' + email)
}

async function requestCode(page: Page, email: string) {
  await page.goto('/')
  await useTurkish(page)
  await expect(page.getByRole('heading', { name: 'Hesabınıza giriş yapın' })).toBeVisible()
  await page.getByLabel('E-posta adresi').fill(email)
  await page.getByRole('button', { name: /Giriş kodu gönder/ }).click()
  await expect(page.getByRole('heading', { name: 'Giriş kodunuzu girin' })).toBeVisible()
}

test('email code sign-in: wrong code, resend countdown, different email, paste', async ({ page }) => {
  await requestCode(page, userEmail)
  await expect(page.getByRole('button', { name: /sn sonra yeniden gönder/ })).toBeDisabled()
  await page.getByLabel('Kodun 1. hanesi').fill('1')
  await page.keyboard.type('11111')
  await expect(page.getByRole('alert')).toContainText('Kod geçersiz veya süresi doldu.')
  await page.getByRole('button', { name: 'Farklı e-posta kullan' }).click()
  await expect(page.getByLabel('E-posta adresi')).toBeVisible()
  await page.getByRole('button', { name: /Giriş kodu gönder/ }).click()
  await expect(page.getByRole('heading', { name: 'Giriş kodunuzu girin' })).toBeVisible()
  // Paste the whole code into the first box.
  const code = await codeFor(userEmail)
  await page.getByLabel('Kodun 1. hanesi').focus()
  await page.evaluate(value => {
    const data = new DataTransfer()
    data.setData('text', value)
    document.activeElement?.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  }, code)
  await expect(page.getByRole('button', { name: 'Menü', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Deep Console' })).toHaveCount(0)
})

test('non administrators are sent home from the Deep Console', async ({ page }) => {
  await requestCode(page, userEmail)
  await page.getByLabel('Kodun 1. hanesi').focus()
  await page.keyboard.type(await codeFor(userEmail))
  await expect(page.getByRole('button', { name: 'Menü', exact: true })).toBeVisible()
  await page.goto('/deep-console/users')
  await expect(page).toHaveURL(/\/$/)
})

test('platform administrator manages a user', async ({ page, browser }) => {
  await requestCode(page, adminEmail)
  await page.getByLabel('Kodun 1. hanesi').focus()
  await page.keyboard.type(await codeFor(adminEmail))
  await expect(page.getByRole('link', { name: 'Deep Console' }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Deep Console' }).first().click()
  await expect(page).toHaveURL(/\/deep-console\/users/)
  await expect(page.getByRole('heading', { name: 'Kullanıcılar', level: 1 })).toBeVisible()

  const colleague = 'e2e-colleague@example.test'
  await page.getByRole('button', { name: 'Platform yöneticisi ekle' }).click()
  await page.getByLabel('E-posta adresleri').fill([colleague, 'e2e-pending@example.test', colleague].join('\n'))
  await page.getByRole('button', { name: '2 adrese yetki ver' }).click()
  await expect(page.getByText('2 adres için platform yöneticiliği tanımlandı.').first()).toBeVisible()
  await page.getByRole('searchbox', { name: 'Kullanıcı ara' }).fill(colleague)
  const reserved = page.getByRole('row').filter({ hasText: colleague })
  await expect(reserved).toContainText('Platform yöneticisi')
  await expect(reserved).toContainText('İlk giriş bekleniyor')

  const firstLogin = await browser.newPage({ baseURL: page.url() })
  try {
    await requestCode(firstLogin, colleague)
    await firstLogin.getByLabel('Kodun 1. hanesi').focus()
    await firstLogin.keyboard.type(await codeFor(colleague))
    await firstLogin.getByRole('link', { name: 'Deep Console' }).first().click()
    await expect(firstLogin.getByRole('heading', { name: 'Kullanıcılar', level: 1 })).toBeVisible()
  } finally {
    await firstLogin.close()
  }

  // Search narrows the list, then open the user.
  await page.getByRole('searchbox', { name: 'Kullanıcı ara' }).fill(userEmail)
  await expect(page.getByRole('row')).toHaveCount(2)
  await page.getByRole('link', { name: new RegExp(userEmail.split('@')[0] as string) }).click()
  await expect(page.getByRole('heading', { name: 'Oturumlar' })).toBeVisible()

  // Roles and sites are edited in a dialog.
  await page.getByRole('button', { name: 'Erişimi düzenle' }).click()
  await page.getByLabel('Bakım').check()
  await page.getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('Erişim güncellendi.').first()).toBeVisible()

  // Ending sessions and disabling the account both ask for confirmation.
  await page.getByRole('button', { name: 'Tüm oturumları sonlandır' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Oturumları sonlandır' }).click()
  await expect(page.getByText(/oturum sonlandırıldı\./).first()).toBeVisible()

  await page.getByRole('switch', { name: 'Hesap etkin' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Devre dışı bırak' }).click()
  await expect(page.getByText('Hesap devre dışı bırakıldı.').first()).toBeVisible()

  // Restore the account so the spec can run again.
  await page.getByRole('switch', { name: 'Hesap etkin' }).click()
  await expect(page.getByText('Hesap etkinleştirildi.').first()).toBeVisible()

  await page.getByRole('link', { name: 'Giriş olayları' }).click()
  await expect(page.getByRole('heading', { name: 'Giriş olayları', level: 1 })).toBeVisible()
  await expect(page.getByRole('table')).toContainText('Giriş yapıldı')
})
