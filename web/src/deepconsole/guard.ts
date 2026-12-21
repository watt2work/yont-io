import type { RouteLocationNormalized } from 'vue-router'
import { currentSession } from '../accessApi'
import { identity } from '../api'

// Only a UX gate: every /admin endpoint rejects non platform administrators on the server.
// The initial navigation runs before the application restores its session, so the guard reads the
// session itself (without waiting on the application) when nothing is loaded yet.
export async function deepConsoleGuard(to: RouteLocationNormalized) {
  if (!to.meta.deepConsole) return true
  if (!identity.value) {
    try {
      identity.value = await currentSession()
    } catch {
      /* Signed out or unreachable: the portal root shows sign-in or its own error. */
    }
  }
  if (identity.value?.platform_admin) return true
  if (!identity.value) {
    try {
      sessionStorage.setItem('yont-io.after-login', to.fullPath)
    } catch {
      /* Sign-in still works; it just opens the home page. */
    }
  }
  return '/'
}
