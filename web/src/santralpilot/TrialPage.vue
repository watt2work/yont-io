<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { request } from '../api'
import { useLoad } from '../context'
import { language } from '../preferences'
import PilotEntry from './PilotEntry.vue'
import CatalogNotice from '../artifacts/CatalogNotice.vue'
import type { Worker } from './metrics'
import ResourceMonitor from './ResourceMonitor.vue'

const tr = computed(() => language.value === 'tr')
const busy = ref(false)
const failed = ref(false)
type Grant = { subject:string; display_name:string; state:string }
const status = useLoad(signal => request<{admin:boolean; access:string; workers:Worker[]}>('/santralpilot', 'GET', undefined, signal))
const grants = useLoad(signal => status.data.value?.admin ?
  request<Grant[]>('/santralpilot/requests','GET',undefined,signal) : Promise.resolve([]))
async function update(subject?:string,state?:'approved'|'rejected'|'revoked') {
  if (busy.value) return
  busy.value=true
  failed.value=false
  try {
    if (subject) await request('/santralpilot/requests/'+encodeURIComponent(subject),'PUT',{state})
    else await request('/santralpilot/requests','POST')
    status.refresh()
  } catch { failed.value=true }
  finally { busy.value=false }
}
const timer=window.setInterval(()=>{ if (!document.hidden && !busy.value) status.refresh() },30000)
onBeforeUnmount(()=>window.clearInterval(timer))
</script>

<template>
  <section class="pilot-workspace">
    <h1>{{ language === 'tr' ? 'SantralPilot AI Denemesi' : 'SantralPilot AI Trial' }}</h1>
    <CatalogNotice />
    <PilotEntry current />
    <p v-if="failed || status.error.value || grants.error.value" role="alert">
      {{ tr ? 'Erişim bilgileri güncellenemedi.' : 'Could not update access.' }}
    </p>
    <template v-if="status.data.value?.admin">
      <section v-for="grant in grants.data.value?.filter(g=>['pending','approved'].includes(g.state))" :key="grant.subject" class="grant">
        <b>{{ grant.display_name || grant.subject }}</b>
        <span>{{ tr ? 'Kaynak izleme' : 'Resource monitoring' }}</span>
        <template v-if="grant.state==='pending'">
          <button type="button" :disabled="busy" @click="update(grant.subject,'approved')">{{ tr ? '7 gün izin ver' : 'Allow 7 days' }}</button>
          <button type="button" :disabled="busy" @click="update(grant.subject,'rejected')">{{ tr ? 'Reddet' : 'Decline' }}</button>
        </template>
        <button v-else type="button" :disabled="busy" @click="update(grant.subject,'revoked')">{{ tr ? 'Erişimi kaldır' : 'Revoke access' }}</button>
      </section>
    </template>
    <p v-else-if="status.data.value?.access==='pending'">{{ tr ? 'İzleme talebi bekliyor.' : 'Monitoring request pending.' }}</p>
    <button v-else-if="status.data.value && status.data.value.access!=='approved'" type="button" :disabled="busy" @click="update()">
      {{ tr ? 'İşlemci ve bellek kullanımını izlemek için erişim iste' : 'Request access to CPU and memory usage' }}
    </button>
    <div v-if="status.data.value?.admin || status.data.value?.access === 'approved'">
      <h2>{{ language === 'tr' ? 'Hesaplama kaynakları' : 'Compute resources' }}</h2>
      <ResourceMonitor :workers="status.data.value.workers || []" />
    </div>
  </section>
</template>

<style scoped>
.grant { display:flex; gap:.8rem; flex-wrap:wrap; align-items:center }
.pilot-workspace { max-width: 72rem; margin: 1.5rem auto; display:grid; gap:1rem; padding:1rem; min-width:0 }
</style>
