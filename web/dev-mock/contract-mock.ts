// Development-only Vite middleware that implements the sign-in and Deep Console API contract
// (/api/v1/session/*, /api/v1/admin/users, /api/v1/admin/login-events) in memory.
// Started by vite.mock.config.ts only; it is never part of the production bundle.
//   YONT_IO_MOCK_METHODS=email,google   providers.methods (empty string = earlier pilot form)
//   code for every address: 123456;   limit@example.com answers 429 (retry_after 42)
//   addresses ending in @operator.example become platform administrators
import type { IncomingMessage, ServerResponse } from 'node:http'
import type { Plugin } from 'vite'

type MockUser = {
  subject: string
  email: string
  display_name: string
  roles: string[]
  sites: string[]
  status: 'active' | 'disabled'
  platform_admin: boolean
  methods: string[]
  created_at: string
  last_login_at: string | null
  online: boolean
}
type MockSession = { id: string; method: string; created_at: string; last_seen_at: string; ip: string; user_agent: string }
type MockEvent = { at: string; subject: string; email: string; action: string; method: string; ip: string; detail: string }

const MIN = 60_000
const agents = [
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15',
  'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',
  'Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0',
]
const people = [
  ['Cihan Taylan', 'cihan@operator.example'], ['Serdar Aksoy', 'serdar@operator.example'], ['Elif Demir', 'elif.demir@ruzgarenerji.example'],
  ['Mehmet Kaya', 'mehmet.kaya@anadolu-hes.example'], ['Ayşe Yıldız', 'ayse.yildiz@gunesyatirim.example'], ['Can Öztürk', 'can.ozturk@gmail.example'],
  ['Zeynep Arslan', 'zeynep@operator.example'], ['Burak Şahin', 'burak.sahin@termikas.example'], ['Deniz Çelik', 'deniz.celik@gmail.example'],
  ['Selin Koç', 'selin.koc@ruzgarenerji.example'], ['Emre Polat', 'emre.polat@anadolu-hes.example'], ['Gizem Aydın', 'gizem.aydin@gunesyatirim.example'],
  ['Kerem Tunç', 'kerem.tunc@termikas.example'], ['Pelin Güneş', 'pelin.gunes@gmail.example'], ['Onur Erdoğan', 'onur.erdogan@ruzgarenerji.example'],
  ['Naz Karaca', 'naz.karaca@anadolu-hes.example'], ['Tolga Bulut', 'tolga.bulut@gunesyatirim.example'], ['İpek Doğan', 'ipek.dogan@termikas.example'],
  ['Barış Aslan', 'baris.aslan@gmail.example'], ['Defne Yavuz', 'defne.yavuz@ruzgarenerji.example'],
]
const sitePool = ['bozcaada-res', 'karacaoren-hes', 'konya-ges-1', 'soma-termik', 'ornek-ruzgar-07']
const rolePool = ['operator', 'maintenance', 'analyst', 'author', 'editor']

const ago = (minutes: number) => new Date(Date.now() - minutes * MIN).toISOString()
const slug = (email: string) => email.split('@')[0]?.replace(/[^a-z0-9]+/gi, '-').toLowerCase() ?? email

function seed() {
  const users: MockUser[] = people.map(([name, email], index) => ({
    subject: slug(email ?? ''),
    email: email ?? '',
    display_name: name ?? '',
    roles: index < 2 ? ['operator', 'admin'] : [rolePool[index % 5] ?? 'operator'].concat(index % 4 === 0 ? ['analyst'] : []),
    sites: index < 2 ? [] : [sitePool[index % 5] ?? 'konya-ges-1'],
    status: index === 7 || index === 13 ? 'disabled' : 'active',
    platform_admin: (email ?? '').endsWith('@operator.example'),
    methods: index % 3 === 0 ? ['email', 'google'] : index % 3 === 1 ? ['email'] : ['google'],
    created_at: ago(60 * 24 * (200 - index * 9)),
    last_login_at: index === 18 ? null : ago(index === 0 ? 2 : index * 53 + 11),
    online: index === 0 || index === 3 || index === 9,
  }))
  for (let extra = 0; extra < 22; extra++) {
    const email = `saha${String(extra + 1).padStart(2, '0')}@ruzgarenerji.example`
    users.push({
      subject: slug(email), email, display_name: `Saha Operatörü ${extra + 1}`, roles: ['operator'], sites: [sitePool[extra % 5] ?? 'konya-ges-1'],
      status: 'active', platform_admin: false, methods: ['email'], created_at: ago(60 * 24 * (40 - extra)), last_login_at: ago(extra * 97 + 30), online: false,
    })
  }
  return users
}

export function contractMock(): Plugin {
  const users = seed()
  const sessions = new Map<string, MockSession[]>()
  const events: MockEvent[] = []
  const login = new Map<string, string>()
  let methods = (process.env.YONT_IO_MOCK_METHODS ?? 'email,google').split(',').map(item => item.trim()).filter(Boolean)

  const record = (action: string, user: Pick<MockUser, 'subject' | 'email'>, method = 'email', detail = '') =>
    events.unshift({ at: new Date().toISOString(), subject: user.subject, email: user.email, action, method, ip: '203.0.113.' + (7 + events.length % 40), detail })
  const sessionsOf = (user: MockUser) => {
    if (!sessions.has(user.subject)) {
      const count = user.status === 'disabled' ? 0 : user.online ? 2 : user.last_login_at ? 1 : 0
      sessions.set(
        user.subject,
        Array.from({ length: count }, (_, index) => ({
          id: (user.subject + 'abcdef012345').replace(/[^a-f0-9]/g, 'a').padEnd(12, '0').slice(index, index + 12).padEnd(12, 'f'),
          method: user.methods[index % user.methods.length] ?? 'email',
          created_at: ago(60 * 5 + index * 600),
          last_seen_at: ago(index * 14 + 1),
          ip: `198.51.100.${20 + index}`,
          user_agent: agents[(user.email.length + index) % agents.length] ?? '',
        })),
      )
    }
    return sessions.get(user.subject) ?? []
  }
  for (const [index, user] of users.slice(0, 12).entries()) {
    record('login_success', user, user.methods[0], '')
    if (index % 4 === 0) record('login_failed', user, 'email', 'Kod geçersiz')
    if (index % 5 === 0) record('login_code_sent', user)
  }
  record('user_disabled', users[7] as MockUser, 'email', 'platform_admin tarafından')
  for (let i = 0; i < 90; i++) {
    const user = users[(i * 7) % users.length] as MockUser
    events.push({ at: ago(i * 38 + 90), subject: user.subject, email: user.email, action: ['login_success', 'login_code_sent', 'login_failed', 'login_success'][i % 4] ?? 'login_success', method: user.methods[0] ?? 'email', ip: `203.0.113.${(i * 11) % 250}`, detail: '' })
  }

  const send = (res: ServerResponse, status: number, body?: unknown, headers: Record<string, string> = {}) => {
    res.writeHead(status, { 'Content-Type': 'application/json', ...headers })
    res.end(body === undefined ? undefined : JSON.stringify(body))
  }
  const readBody = (req: IncomingMessage) =>
    new Promise<Record<string, unknown>>(resolve => {
      let raw = ''
      req.on('data', chunk => { raw += chunk })
      req.on('end', () => { try { resolve(JSON.parse(raw || '{}')) } catch { resolve({}) } })
    })
  const sessionBody = (user: MockUser) => ({
    subject: user.subject, display_name: user.display_name, roles: user.roles, sites: [], enterprise: 'Watt2Work',
    equipment_ids: null, synthetic: false, email: user.email, platform_admin: user.platform_admin,
  })
  const cookieUser = (req: IncomingMessage) => {
    const match = /mock_session=([^;]+)/.exec(req.headers.cookie ?? '')
    const subject = match ? decodeURIComponent(match[1] ?? '') : ''
    return users.find(user => user.subject === subject && user.status === 'active')
  }
  const signIn = (res: ServerResponse, user: MockUser, method: string) => {
    if (!user.methods.includes(method)) user.methods.push(method)
    user.last_login_at = new Date().toISOString()
    user.online = true
    sessionsOf(user).push({ id: Math.random().toString(16).slice(2, 14).padEnd(12, '0'), method, created_at: user.last_login_at, last_seen_at: user.last_login_at, ip: '127.0.0.1', user_agent: agents[0] ?? '' })
    record('login_success', user, method)
    send(res, 200, sessionBody(user), { 'Set-Cookie': `mock_session=${encodeURIComponent(user.subject)}; Path=/; HttpOnly; SameSite=Lax` })
  }
  const upsert = (email: string) => {
    let user = users.find(item => item.email === email)
    if (!user) {
      user = {
        subject: slug(email), email, display_name: '', roles: ['operator'], sites: [], status: 'active',
        platform_admin: email.endsWith('@operator.example'), methods: [], created_at: new Date().toISOString(), last_login_at: null, online: false,
      }
      users.unshift(user)
      record('user_created', user)
    }
    return user
  }
  const pageOf = <T,>(items: T[], url: URL, fallback = 50) => {
    const size = Math.min(200, Math.max(1, Number(url.searchParams.get('size')) || fallback))
    const page = Math.max(1, Number(url.searchParams.get('page')) || 1)
    return { items: items.slice((page - 1) * size, page * size), total: items.length }
  }

  return {
    name: 'yont-io-contract-mock',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const url = new URL(req.url ?? '/', 'http://mock.local')
        const path = url.pathname
        if (path === '/__mock/methods') {
          methods = (url.searchParams.get('value') ?? '').split(',').filter(Boolean)
          return send(res, 200, { methods })
        }
        if (!path.startsWith('/api/v1/')) return next()
        const route = path.slice('/api/v1'.length)
        const method = req.method ?? 'GET'
        const me = cookieUser(req)

        if (route === '/session/providers') {
          return send(res, 200, { methods, synthetic: false, ...(methods.length ? {} : { mode: 'pilot', login_url: '/api/v1/session/login' }) })
        }
        if (route === '/session' && method === 'GET') return me ? send(res, 200, sessionBody(me)) : send(res, 401, { detail: 'Oturum yok.' })
        if (route === '/session/email/start' && method === 'POST') {
          const { email } = await readBody(req)
          if (typeof email !== 'string' || !/^\S+@\S+\.\S+$/.test(email)) return send(res, 422, { detail: 'Geçersiz e-posta.' })
          if (email.toLowerCase() === 'limit@example.com') return send(res, 429, { detail: 'Çok fazla istek.', retry_after: 42 }, { 'Retry-After': '42' })
          const known = users.find(user => user.email === email.toLowerCase())
          if (known) record('login_code_sent', known)
          login.set(email.toLowerCase(), '123456')
          return send(res, 202, { status: 'sent', resend_after: 60 })
        }
        if (route === '/session/email/verify' && method === 'POST') {
          const { email, code } = await readBody(req)
          const address = String(email ?? '').toLowerCase()
          if (!login.has(address) || login.get(address) !== code) {
            const known = users.find(user => user.email === address)
            if (known) record('login_failed', known, 'email', 'Kod geçersiz')
            return send(res, 400, { detail: 'Kod geçersiz veya süresi doldu.' })
          }
          login.delete(address)
          const user = upsert(address)
          if (user.status === 'disabled') return send(res, 400, { detail: 'Kod geçersiz veya süresi doldu.' })
          return signIn(res, user, 'email')
        }
        if (route === '/session/login' && method === 'POST') {
          const { username } = await readBody(req)
          const user = users.find(item => item.subject === username || item.email === username) ?? upsert(`${String(username)}@pilot.local`)
          return signIn(res, user, 'pilot')
        }
        if (route === '/session/dev' && method === 'POST') {
          const { email } = await readBody(req)
          return signIn(res, upsert(String(email).toLowerCase()), 'dev')
        }
        if (route === '/session/google') {
          res.writeHead(302, { Location: url.searchParams.get('next') || '/' })
          return res.end()
        }
        if (route === '/session/logout') return send(res, 204, undefined, { 'Set-Cookie': 'mock_session=; Path=/; Max-Age=0' })
        if (route === '/session/presence') return send(res, 204)

        if (route.startsWith('/admin/users') || route === '/admin/login-events') {
          if (!me) return send(res, 401, { detail: 'Oturum açılamadı veya süresi doldu.' })
          if (!me.platform_admin) return send(res, 403, { detail: 'Bu işlem için yetkiniz yok.' })
          if (route === '/admin/login-events') return send(res, 200, pageOf(events, url))
          if (route === '/admin/users/platform-grants' && method === 'POST') {
            const { emails } = await readBody(req)
            if (!Array.isArray(emails) || !emails.length || emails.length > 50 || emails.some(email =>
              typeof email !== 'string' || email.trim().length > 254 || !/^[^@\s*,;<>]{1,64}@[^@\s*,;<>]+\.[^@\s*,;<>]+$/.test(email.trim()))) {
              return send(res, 422, { detail: 'Geçersiz e-posta listesi.' })
            }
            const addresses = new Set(emails.map(email => String(email).trim().toLowerCase()))
            const disabled = users.find(user => user.status === 'disabled' && addresses.has(user.email))
            if (disabled) return send(res, 409, { detail: disabled.email })
            for (const address of addresses) {
              const user = upsert(address)
              if (!user.platform_admin) record('platform_grant', user)
              user.platform_admin = true
            }
            return send(res, 200, { count: addresses.size })
          }
          if (route === '/admin/users' && method === 'GET') {
            const q = (url.searchParams.get('q') ?? '').toLowerCase()
            const status = url.searchParams.get('status')
            const by = url.searchParams.get('method')
            const list = users.filter(user =>
              (!q || user.email.toLowerCase().includes(q) || user.display_name.toLowerCase().includes(q))
              && (!status || user.status === status) && (!by || user.methods.includes(by)))
            return send(res, 200, pageOf(list, url))
          }
          const detail = /^\/admin\/users\/([^/]+)(\/sessions\/revoke)?$/.exec(route)
          const user = detail ? users.find(item => item.subject === decodeURIComponent(detail[1] ?? '')) : undefined
          if (!user) return send(res, 404, { detail: 'Kayıt bulunamadı.' })
          if (detail?.[2] && method === 'POST') {
            const revoked = sessionsOf(user).length
            sessions.set(user.subject, [])
            user.online = false
            record('sessions_revoked', user, 'email', `${revoked} oturum`)
            return send(res, 200, { revoked })
          }
          if (method === 'PATCH') {
            const patch = await readBody(req)
            const otherAdmin = users.some(item => item.subject !== user.subject && item.platform_admin && item.status === 'active' && item.last_login_at)
            if ((patch.status === 'disabled' && user.subject === me.subject)
              || (!otherAdmin && user.platform_admin && (patch.platform_admin === false || patch.status === 'disabled'))) {
              return send(res, 409, { detail: 'Son platform yöneticisi kaldırılamaz.' })
            }
            if (Array.isArray(patch.roles)) user.roles = patch.roles.map(String)
            if (Array.isArray(patch.sites)) user.sites = patch.sites.map(String)
            if (typeof patch.platform_admin === 'boolean') user.platform_admin = patch.platform_admin
            if (patch.status === 'active' || patch.status === 'disabled') {
              if (patch.status === 'disabled' && user.status === 'active') record('user_disabled', user)
              user.status = patch.status
              if (patch.status === 'disabled') { sessions.set(user.subject, []); user.online = false }
            }
            return send(res, 200, user)
          }
          const own = events.filter(item => item.subject === user.subject).slice(0, 50).map(item => ({ at: item.at, action: item.action, detail: item.detail || `${item.method} · ${item.ip}` }))
          return send(res, 200, {
            user,
            identities: user.methods.map(provider => ({ provider, email: user.email, created_at: user.created_at })),
            sessions: sessionsOf(user),
            events: own,
          })
        }
        return send(res, 404, { detail: 'Mock: uç tanımlı değil.' })
      })
    },
  }
}
