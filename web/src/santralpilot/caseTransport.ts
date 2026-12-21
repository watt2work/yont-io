import { computed } from 'vue'
import { identity } from '../api'
import { message } from '../i18n'

export const rehearsal = location.hostname === '127.0.0.1' &&
  !!document.querySelector('meta[name="yont-io-rehearsal"][content="local"]')

// Only the portal can authorize a hosted operation. A guest never probes a lab address.
export const canPresent = computed(() => rehearsal || identity.value?.platform_admin === true)

class CaseRequestError extends Error {
  constructor(readonly status:number, readonly retryAfter:number|undefined, readonly detail:string) {
    super('No verified worker result')
  }
}

export function caseLimitNotice(cause:unknown) {
  if (!(cause instanceof CaseRequestError) || cause.status !== 429) return null
  if (cause.detail === 'Günlük yapay zekâ kotası doldu.') {
    return cause.retryAfter === undefined
      ? 'Günlük yapay zekâ kotası doldu.'
      : message('Günlük yapay zekâ kotası doldu. Yaklaşık {n} dakika sonra tekrar deneyin.',
          {n:Math.ceil(cause.retryAfter / 60)})
  }
  return 'Çok fazla istek var. Biraz sonra tekrar deneyin.'
}

export async function caseRequest(operation:string, packet:string, signal:AbortSignal, headers:Record<string,string>={}) {
  if (!canPresent.value) throw new Error('No presenter session')
  const prefix = rehearsal ? '/rehearsal/' : '/api/v1/santralpilot/cases/'
  const marker = rehearsal ? 'X-Rehearsal' : 'X-YONT-IO-Case'
  const response = await fetch(prefix+operation+'/'+packet, {
    method:'POST', signal, headers:{[marker]:'1', ...headers}, credentials:'same-origin', redirect:'error',
  })
  if (!rehearsal && response.status === 401) identity.value = null
  if (!response.ok) {
    const header = Number(response.headers.get('Retry-After'))
    const retry = Number.isSafeInteger(header) && header > 0 ? header : undefined
    const body = response.status === 429 ? await response.json().catch(() => null) : null
    throw new CaseRequestError(response.status, retry, typeof body?.detail === 'string' ? body.detail : '')
  }
  return response
}
