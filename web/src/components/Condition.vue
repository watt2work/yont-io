<script setup lang="ts">
import { theme, language } from '../preferences'
import { t } from '../i18n'
import { roleLabel } from '../navigation'
import { computed, ref, watch } from 'vue'
import { Activity, FlaskConical } from 'lucide-vue-next'
import { API_BASE, sitePath, describeError, request, session, type Scope } from '../api'
import { useLoad } from '../context'
import RecordTable from './RecordTable.vue'

type Row = Record<string,unknown>
type Overview = { features: Row[]; models: Row[]; scores: Row[]; waves: Row[]; rules: Row[] }
const props = defineProps<{ scope: Scope; readOnly?: boolean }>()
const open = ref(false)
const method = ref<'pca'|'logistic'>('pca')
const chosen = ref('')
const reason = ref('')
const signature = ref('')
const selectedFeature = ref('')
const featureLabel = ref<'0'|'1'>('0')
const labelProvenance = ref('')
const includeHealthy = ref(false)
const wave = ref('')
const horizon = ref(300)
const message = ref('')
const error = ref('')
const pending = ref(false)
const roles = computed(() => session.value?.roles ?? [])
const fde = computed(() => !props.readOnly && roles.value.some(role => role === 'fde' || role === 'admin'))
const maintenance = computed(() => !props.readOnly && roles.value.includes('maintenance'))
const canReview = computed(() => fde.value || maintenance.value)
const query = computed(() => new URLSearchParams(props.scope))
const waveQuery = computed(() => new URLSearchParams({ ...props.scope, theme: theme.value, language: language.value }))
const data = useLoad(async abort => open.value ? await request<Overview>('/condition/overview?' + query.value,'GET',undefined,abort) : undefined)
const modelId = (row: Row) => typeof (row.model_id ?? row.id) === 'string' ? String(row.model_id ?? row.id) : ''
const waveId = (row: Row) => typeof (row.wave_id ?? row.id) === 'string' ? String(row.wave_id ?? row.id) : ''
const modelChoices = computed(() => data.data.value?.models.filter(row => modelId(row) && row.state !== 'active') || [])
const model = computed(() => modelChoices.value.find(row => modelId(row) === chosen.value))
const approvals = computed(() => Array.isArray(model.value?.approvals) ? model.value.approvals as { role: string; subject: string }[] : [])
const matchesRoles = computed(() => (['maintenance','fde'] as const).filter(role =>
  model.value?.state === 'shadow' && roles.value.includes(role)
  && !approvals.value.some(approval => approval.role === role || approval.subject === session.value?.subject)))
const canActivate = computed(() => fde.value && approvals.value.some(row => row.role === 'maintenance') && approvals.value.some(row => row.role === 'fde'))
const waveRows = computed(() => data.data.value?.waves.filter(row => waveId(row)) || [])
watch(() => [props.scope.site_id,props.scope.equipment_id], () => {
  chosen.value = ''; wave.value = ''; reason.value = ''; signature.value = ''; selectedFeature.value = ''; message.value = ''; error.value = ''
})
async function act(action: 'replay' | 'train' | 'score' | 'approve' | 'activate' | 'label', role?: 'maintenance'|'fde') {
  const scope = { ...props.scope }
  pending.value = true
  message.value = ''; error.value = ''
  try {
    if (action === 'replay') await request('/condition/replay','POST',scope)
    if (action === 'train') await request('/condition/train','POST',{ ...scope, method: method.value, horizon_seconds: horizon.value })
    if (action === 'score') await request('/condition/score','POST',scope)
    if (action === 'approve') {
      if (!reason.value.trim()) { error.value = 'Onay gerekçesi gerekli.'; return }
      await request('/condition/models/' + encodeURIComponent(chosen.value) + '/approve','POST',{ ...scope, role, reason: reason.value.trim() })
    }
    if (action === 'label') {
      await request('/condition/features/' + encodeURIComponent(selectedFeature.value) + '/labels','POST',{
        ...scope, horizon_seconds: horizon.value, label: Number(featureLabel.value), healthy: featureLabel.value === '0' && includeHealthy.value, provenance: labelProvenance.value.trim(),
      })
    }
    if (action === 'activate') {
      await request('/condition/models/' + encodeURIComponent(chosen.value) + '/activate','POST',{ ...scope, reason: reason.value.trim(), ...(signature.value.trim() ? { signature: signature.value.trim() } : {}) })
      chosen.value = ''; reason.value = ''
    }
    if (scope.site_id !== props.scope.site_id || scope.equipment_id !== props.scope.equipment_id) return
    message.value = { replay: 'Sentetik koşul tekrarı işlendi.', train: 'Model revizyonu kaydedildi.', score: 'Gölge ve etkin değerlendirme kuyruğu işlendi.', approve: 'Bağımsız model onayı kaydedildi.', activate: 'Model etkinleştirme kaydı işlendi.', label: 'Pencere etiketi revizyonu kaydedildi.' }[action]
    data.refresh()
  } catch (cause) { error.value = describeError(cause) }
  finally { pending.value = false }
}
</script>
<template>
  <section class="panel">
    <div class="panel-head">
      <div><h2>{{ t('Koşul izleme ve modeller') }}</h2><p>{{ t('Sinyal özellikleri, kural revizyonu ve model skoru') }}</p></div>
      <button type="button" :aria-expanded="open" @click="open = !open"><Activity :size="15" />{{ open ? t('Koşul izlemeyi kapat') : t('Koşul izlemeyi aç') }}</button>
    </div>
    <div v-if="open" class="panel-pad stack">
      <p v-if="data.loading.value && !data.data.value" class="empty" role="status">{{ t('Koşul kayıtları yükleniyor…') }}</p>
      <p v-if="data.error.value || error" class="notice error" role="alert">{{ t(data.error.value || error) }}</p>
      <p v-if="message" class="notice" role="status">{{ t(message) }}</p>
      <template v-if="data.data.value">
        <template v-if="canReview">
          <div v-if="session?.synthetic" class="panel-actions">
            <button type="button" :disabled="pending" @click="act('replay')"><FlaskConical :size="15" />{{ t('Sentetik koşulu tekrar oynat') }}</button>
          </div>
          <form class="form-fields" @submit.prevent="act('train')">
            <label>{{ t('Model yöntemi') }} <select v-model="method"><option value="pca">PCA</option><option value="logistic">{{ t('Lojistik regresyon') }}</option></select></label>
            <label>{{ t('Ufuk (saniye)') }} <input v-model.number="horizon" type="number" min="0" max="86400" required /></label>
            <div class="panel-actions"><button class="primary" type="submit" :disabled="pending">{{ t('Eğitim çalıştır') }}</button>
              <button type="button" :disabled="pending" @click="act('score')">{{ t('Model skorlarını hesapla') }}</button>
            </div>
          </form>
          <form v-if="modelChoices.length" class="form-fields" @submit.prevent="act('activate')">
            <label>{{ t('İncelenecek model revizyonu') }} <select v-model="chosen" required><option value="">{{ t('Model seçin') }}</option><option v-for="item in modelChoices" :key="modelId(item)" :value="modelId(item)">{{ String(item.method || item.model_kind || 'Model') }} · {{ modelId(item) }}</option></select></label>
            <label>{{ t('İşlem gerekçesi') }} <input v-model="reason" required maxlength="4000" /></label>
            <label v-if="canActivate && !session?.synthetic">{{ t('Paketin ayrık imzası') }} <input v-model="signature" maxlength="500" /></label>
            <div class="panel-actions">
              <button v-for="role in matchesRoles" :key="role" type="button" :disabled="pending" @click="act('approve',role)">{{ role === 'maintenance' ? t('Bakım onayı ver') : t('FDE onayı ver') }}</button>
              <button v-if="canActivate" type="submit" :disabled="pending">{{ t('Modeli etkinleştir') }}</button>
            </div>
            <p v-if="chosen && approvals.length" class="wide small muted">{{ approvals.map(row => roleLabel(String(row.role)) + ' · ' + row.subject).join(' / ') }}</p>
          </form>
        </template>
        <form v-if="maintenance && data.data.value.features.length" class="form-fields" @submit.prevent="act('label')">
          <label>{{ t('Etiketlenecek özellik penceresi') }} <select v-model="selectedFeature" required><option value="">{{ t('Pencere seçin') }}</option><option v-for="item in data.data.value.features" :key="String(item.feature_id)" :value="String(item.feature_id)">{{ item.window_start }} · r{{ item.revision }}</option></select></label>
          <label>{{ t('Bakım etiketi') }} <select v-model="featureLabel"><option value="0">{{ t('Arıza kanıtı yok') }}</option><option value="1">{{ t('Arıza kanıtı var') }}</option></select></label>
          <label v-if="featureLabel === '0'" class="check"><input v-model="includeHealthy" type="checkbox" />{{ t('Sağlıklı örnek') }}</label>
          <label>{{ t('Kanıt kaydı') }} <input v-model="labelProvenance" required maxlength="4000" /></label>
          <button type="submit" :disabled="pending">{{ t('Pencere etiketi ekle') }}</button>
        </form>
        <h3>{{ t('Kural kayıtları') }}</h3><RecordTable :rows="data.data.value.rules" :label="t('Kural kayıtları')" />
        <h3>{{ t('Model revizyonları') }}</h3><RecordTable :rows="data.data.value.models" :label="t('Model revizyonları')" />
        <h3>{{ t('Son model skorları') }}</h3><RecordTable :rows="data.data.value.scores" :label="t('Son model skorları')" />
        <h3>{{ t('Son hesaplanan özellikler') }}</h3><RecordTable :rows="data.data.value.features" :label="t('Son hesaplanan özellikler')" />
        <div v-if="waveRows.length" class="stack">
          <label>{{ t('Titreşim dalga kaydı') }} <select v-model="wave"><option value="">{{ t('Kayıt seçin') }}</option><option v-for="item in waveRows" :key="waveId(item)" :value="waveId(item)">{{ String(item.window_start || item.source_time || waveId(item)) }}</option></select></label>
          <img v-if="wave" class="wave-chart" :src="sitePath(API_BASE) + '/condition/waves/' + encodeURIComponent(wave) + '/plot.svg?' + waveQuery" :alt="t('Seçilen titreşim dalga kaydının zaman grafiği')" />
        </div>
      </template>
    </div>
  </section>
</template>
<style scoped>
.check { display: flex; align-items: center; }
.check input { min-height: 18px; accent-color: var(--accent); }
.wave-chart { display: block; max-width: 100%; height: auto; background: var(--surface); border-radius: 7px; }
</style>
