<script setup lang="ts">
import { message as notice, t, type Message } from '../i18n'
import { computed, ref, watch } from 'vue'
import { PackageCheck, RotateCcw } from 'lucide-vue-next'
import { describeError, request, session } from '../api'
import { useLoad, useScope } from '../context'
import RecordTable from './RecordTable.vue'

type Row = Record<string,unknown>
type Release = {
  site_id: string; instance_id: string; core_version: string; generation: number; active_digest: string | null
  release: null | { manifest: { release_id: string; modules: Row[]; models: Row[] }; model_evidence: Row[] }
  history: (Row & { generation: number })[]
}
const { siteId } = useScope()
const access = computed(() => session.value?.roles.includes('fde') && session.value?.equipment_ids === null)
const state = useLoad(abort => request<Release>('/extensions/state?site_id=' + encodeURIComponent(siteId.value),'GET',undefined,abort))
const packageText = ref('')
const reason = ref('')
const rollbackReason = ref('')
const target = ref(1)
const message = ref<string | Message>('')
const error = ref('')
const busy = ref(false)
const history = computed(() => [{ generation: 1 }, ...(state.data.value?.history || [])]
  .filter(row => row.generation < (state.data.value?.generation ?? 0)))
watch(siteId, () => {
  packageText.value = ''; reason.value = ''; rollbackReason.value = ''; target.value = 1; message.value = ''; error.value = ''
})
async function readFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  if (file.size > 65000) { error.value = 'Yayın tanımı en çok 65 kB olabilir.'; return }
  packageText.value = await file.text()
  error.value = ''
}
async function change(operation: 'apply'|'rollback') {
  if (!state.data.value) return
  let payload: Record<string,unknown>
  const site = siteId.value
  const expected_generation = state.data.value.generation
  error.value = ''; message.value = ''
  if (operation === 'apply') {
    try {
      const value = JSON.parse(packageText.value)
      if (!value || typeof value !== 'object' || !value.manifest || typeof value.signature !== 'string') throw new Error()
      payload = { manifest: value.manifest, signature: value.signature, expected_generation, reason: reason.value.trim() }
    } catch { error.value = 'JSON dosyasında manifest ve ayrık imza alanı bulunmalı.'; return }
  } else {
    payload = { site_id: site, target_generation: target.value, expected_generation, reason: rollbackReason.value.trim() }
  }
  busy.value = true
  try {
    const result = await request<{ generation: number }>('/extensions/' + operation,'POST',payload)
    if (site !== siteId.value) return
    message.value = notice(operation === 'apply' ? 'Yayın uygulandı. Nesil {generation}.' : 'Önceki yayın durumu geri yüklendi. Nesil {generation}.', { generation: result.generation })
    reason.value = ''; rollbackReason.value = ''
    state.refresh()
    window.dispatchEvent(new CustomEvent('yont-io-module-preferences'))
  } catch (cause) { error.value = describeError(cause) }
  finally { busy.value = false }
}
</script>
<template>
  <div v-if="access" class="stack">
    <section class="panel">
      <div class="panel-head"><div><h2>{{ t('İmzalı kurulum yayınları') }}</h2><p>{{ t('Modül ve yerel model sürümleri') }}</p></div><PackageCheck :size="17" class="muted" /></div>
      <p v-if="state.loading.value && !state.data.value" class="empty" role="status">{{ t('Kurulum yayınları yükleniyor…') }}</p>
      <p v-if="state.error.value || error" class="notice error" role="alert">{{ t(state.error.value || error) }}</p>
      <p v-if="message" class="notice" role="status">{{ t(message) }}</p>
      <template v-if="state.data.value">
        <dl class="ledger panel-pad">
          <dt>{{ t('Kurulum') }}</dt><dd><code>{{ state.data.value.instance_id }}</code> · {{ state.data.value.site_id }}</dd>
          <dt>{{ t('Çekirdek') }}</dt><dd>{{ state.data.value.core_version }}</dd>
          <dt>{{ t('Etkin nesil') }}</dt><dd>{{ state.data.value.generation }}</dd>
          <dt>{{ t('Etkin yayın') }}</dt><dd>{{ state.data.value.release?.manifest.release_id || t('Çekirdek kurulum') }}</dd>
          <dt>{{ t('İçerik özeti') }}</dt><dd><code>{{ state.data.value.active_digest || '—' }}</code></dd>
        </dl>
        <form class="panel-pad form-fields" @submit.prevent="change('apply')">
          <label>{{ t('İmzalı yayın dosyası') }} <input type="file" accept="application/json,.json" @change="readFile" /></label>
          <label>{{ t('Değişiklik gerekçesi') }} <input v-model="reason" required minlength="3" maxlength="500" /></label>
          <label class="wide">{{ t('Yayın JSON içeriği') }} <textarea v-model="packageText" required maxlength="65000" spellcheck="false"></textarea></label>
          <button class="primary" type="submit" :disabled="busy">{{ t('İmzayı doğrula ve uygula') }}</button>
        </form>
        <form v-if="history.length" class="panel-pad form-fields" @submit.prevent="change('rollback')">
          <label>{{ t('Geri dönülecek nesil') }} <select v-model.number="target"><option v-for="item in history" :key="item.generation" :value="item.generation">{{ item.generation }}</option></select></label>
          <label>{{ t('Geri dönüş gerekçesi') }} <input v-model="rollbackReason" required minlength="3" maxlength="500" /></label>
          <button type="submit" :disabled="busy"><RotateCcw :size="15" />{{ t('Önceki nesle dön') }}</button>
        </form>
      </template>
    </section>
    <section v-if="state.data.value?.release?.model_evidence.length" class="panel">
      <div class="panel-head"><h2>{{ t('Yerel model uyumluluk kanıtı') }}</h2></div>
      <RecordTable :rows="state.data.value.release.model_evidence" :fields="['id','task','revision','sha256','execution','startup_seconds','elapsed_seconds']" :label="t('Yerel model uyumluluk kanıtı')" />
    </section>
    <section v-if="state.data.value" class="panel">
      <div class="panel-head"><h2>{{ t('Uygulama ve geri dönüş geçmişi') }}</h2></div>
      <RecordTable :rows="state.data.value.history" :fields="['generation','operation','actor','reason','changed_at','prior_digest','active_digest']" :label="t('Yayın geçmişi')" />
    </section>
  </div>
</template>
