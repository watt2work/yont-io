import { expect, test } from '@playwright/test'

test('platform admin can set and restore one account quota', async ({ page }) => {
  const user = {
    subject: 'target', email: 'target@example.test', display_name: 'Target',
    roles: ['operator'], sites: [], status: 'active', platform_admin: false,
    created_at: '2026-12-01T09:00:00Z', last_login_at: null, online: false,
    methods: [], ai_daily_quota: null as number | null, default_ai_daily_quota: 100,
  }
  const edits: unknown[] = []
  await page.route('**/api/v1/session', r => r.fulfill({
    json: { subject: 'admin', roles: ['admin'], sites: [], platform_admin: true, site_catalog: {}, synthetic: true },
  }))
  await page.route('**/api/v1/admin/users/target', r => {
    if (r.request().method() === 'PATCH') {
      const body = r.request().postDataJSON()
      edits.push(body)
      user.ai_daily_quota = body.ai_daily_quota
      return r.fulfill({ json: user })
    }
    return r.fulfill({ json: { user, identities: [], sessions: [], events: [] } })
  })
  await page.goto('/deep-console/users/target?lang=tr')
  const quota = page.getByRole('spinbutton', { name: 'Hesaba özel kota' })
  const save = page.getByRole('button', { name: 'Kotayı kaydet' })
  await expect(page.getByText('Geçerli sınır: 100 istek / 24 saat.', { exact: false })).toBeVisible()
  await quota.fill('1001')
  await expect(save).toBeDisabled()
  await quota.fill('150')
  await save.click()
  await expect(page.getByText('Geçerli sınır: 150 istek / 24 saat.', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Varsayılanı kullan (100)' }).click()
  await expect(page.getByText('Geçerli sınır: 100 istek / 24 saat.', { exact: false })).toBeVisible()
  expect(edits).toEqual([{ ai_daily_quota: 150 }, { ai_daily_quota: null }])
})
