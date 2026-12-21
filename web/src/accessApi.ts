// Sign-in and Deep Console endpoints (see the API contract in docs: sozlesme.md).
// A dedicated client: the general `request` helper routes by facility and drops `retry_after`,
// and these endpoints are account level.
import { identity, API_BASE, type Session } from './api'

export type AuthMethod = 'email' | 'google'

export type AccessUser = {
  subject: string
  email: string
  display_name: string
  roles: string[]
  sites: string[]
  status: 'active' | 'disabled'
  platform_admin: boolean
  methods: AuthMethod[]
  created_at: string
  last_login_at: string | null
  online: boolean
  ai_daily_quota?: number | null
  default_ai_daily_quota?: number
}
export type AccessSession = { id: string; method: string; created_at: string; last_seen_at: string; ip: string; user_agent: string }
export type AccessIdentity = { provider: string; email: string; created_at: string }
export type AccessEvent = { at: string; action: string; detail: string }
export type UserDetail = { user: AccessUser; identities: AccessIdentity[]; sessions: AccessSession[]; events: AccessEvent[] }
export type LoginEvent = { at: string; subject: string; email: string; action: string; method: string; ip: string }
export type Page<T> = { items: T[]; total: number }
export type UserPatch = { roles?: string[]; sites?: string[]; status?: 'active' | 'disabled'; platform_admin?: boolean; ai_daily_quota?: number | null }
export type UserQuery = { q: string; status: string; method: string; page: number; size: number }

export class AccessError extends Error {
  readonly status: number
  readonly retryAfter?: number
  constructor(status: number, detail: string, retryAfter?: number) {
    super(detail)
    this.status = status
    this.retryAfter = retryAfter
  }
}

async function call<T>(path: string, method = 'GET', data?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_BASE + path, {
      method,
      signal,
      credentials: 'same-origin',
      headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: data === undefined ? undefined : JSON.stringify(data),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new AccessError(0, '')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const retry = Number(body?.retry_after ?? response.headers.get('Retry-After'))
    if (response.status === 401 && !signal?.aborted && path.startsWith('/admin/')) identity.value = null
    throw new AccessError(
      response.status,
      typeof body?.detail === 'string' ? body.detail : '',
      Number.isFinite(retry) && retry > 0 ? Math.ceil(retry) : undefined,
    )
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export const currentSession = () => call<Session>('/session')
export const startEmail = (email: string) => call<{ status: string; resend_after: number }>('/session/email/start', 'POST', { email })
export const verifyEmail = (email: string, code: string) => call<Session>('/session/email/verify', 'POST', { email, code })
export const googleUrl = (next: string) => API_BASE + '/session/google?next=' + encodeURIComponent(next)

export const listUsers = (query: UserQuery, signal?: AbortSignal) => {
  const params = new URLSearchParams({ page: String(query.page), size: String(query.size) })
  if (query.q) params.set('q', query.q)
  if (query.status) params.set('status', query.status)
  if (query.method) params.set('method', query.method)
  return call<Page<AccessUser>>('/admin/users?' + params, 'GET', undefined, signal)
}
export const userDetail = (subject: string, signal?: AbortSignal) =>
  call<UserDetail>('/admin/users/' + encodeURIComponent(subject), 'GET', undefined, signal)
export const patchUser = (subject: string, patch: UserPatch) =>
  call<AccessUser>('/admin/users/' + encodeURIComponent(subject), 'PATCH', patch)
export const grantPlatformAccess = (emails: string[]) =>
  call<{ count: number }>('/admin/users/platform-grants', 'POST', { emails })
export const revokeSessions = (subject: string) =>
  call<{ revoked: number }>('/admin/users/' + encodeURIComponent(subject) + '/sessions/revoke', 'POST')
export const listLoginEvents = (page: number, size: number, signal?: AbortSignal) =>
  call<Page<LoginEvent>>('/admin/login-events?' + new URLSearchParams({ page: String(page), size: String(size) }), 'GET', undefined, signal)
