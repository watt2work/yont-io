import { watch, type Ref } from 'vue'
import { identity, request } from './api'

export type Presence = { count: number; users?: {subject:string; display_name:string; last_seen_at:string}[] }

export function usePortalHeartbeat(module: Ref<string>, site: Ref<string>) {
  const tab = crypto.randomUUID()
  watch(() => identity.value?.subject, (subject, _, cleanup) => {
    if (!subject) return
    const controller = new AbortController()
    let lastInput = Date.now(), lastState = '', pending = false, queued = false
    const state = () => ({tab, module: module.value, site_id: site.value || null,
      visible: !document.hidden, attentive: !document.hidden && document.hasFocus() && Date.now() - lastInput < 60000})
    async function beat() {
      if (controller.signal.aborted) return
      if (pending) { queued = true; return }
      pending = true
      const body = state()
      lastState = JSON.stringify(body)
      try { await request('/session/presence', 'POST', body, controller.signal) }
      catch { /* A later heartbeat resumes the observed interval. */ }
      finally {
        pending = false
        if (queued) { queued = false; void beat() }
      }
    }
    function changed() { if (JSON.stringify(state()) !== lastState) void beat() }
    function input() { lastInput = Date.now(); changed() }
    void beat()
    const timer = window.setInterval(() => { if (!document.hidden) void beat() }, 30000)
    const stop = watch([module, site], changed, {flush:'post'})
    for (const event of ['pointerdown','keydown','scroll','pointermove']) window.addEventListener(event,input,{passive:true})
    for (const event of ['blur','focus']) window.addEventListener(event,changed)
    document.addEventListener('visibilitychange',changed)
    cleanup(() => {
      clearInterval(timer); stop(); controller.abort()
      for (const event of ['pointerdown','keydown','scroll','pointermove']) window.removeEventListener(event,input)
      for (const event of ['blur','focus']) window.removeEventListener(event,changed)
      document.removeEventListener('visibilitychange',changed)
    })
  }, { immediate: true })
}
