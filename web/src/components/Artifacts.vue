<script setup lang="ts">
import { message as notice, t, type Message } from '../i18n'
import { assetName, artifactStatus as label } from '../navigation'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ExternalLink, FilePlus2, PackageCheck } from 'lucide-vue-next'
import { describeError, request, session, utc } from '../api'
import { useLoad, useScope } from '../context'
import AnomalyCaseLibrary from '../artifacts/AnomalyCaseLibrary.vue'
import ArtifactGallery from '../artifacts/ArtifactGallery.vue'
import ModelGallery from '../artifacts/hydro/ModelGallery.vue'
import ArtifactFrame from './ArtifactFrame.vue'
import ArtifactJobs from './ArtifactJobs.vue'

type Artifact = {
  id: string; title: string; description: string; version: string; status: string; digest: string
  created_at: string; author: string; equipment_ids: string[]; reviewed_by?: string; has_python?: boolean
}
const { scope, assets } = useScope()
const route = useRoute()
const url = computed(() => '/artifacts?site_id=' + encodeURIComponent(scope.value.site_id))
const list = useLoad(abort => request<{ artifacts: Artifact[] }>(url.value,'GET',undefined,abort))
const modelSites = computed(() => scope.value.site_id ? [{ id: scope.value.site_id, name: session.value?.site_catalog?.[scope.value.site_id] || session.value?.enterprise || scope.value.site_id }] : [])
const roles = computed(() => session.value?.roles || [])
const caseLibrarySites = computed(() => scope.value.site_id
  ? [{ id: scope.value.site_id, roles: roles.value, equipmentIds: session.value?.equipment_ids }]
  : [])
const caseLibraryEquipment = computed(() => typeof route.query.equipment === 'string' && route.query.equipment
  ? route.query.equipment : undefined)
const canSubmit = computed(() => roles.value.some(role => ['author','fde'].includes(role)))
const canReview = computed(() => roles.value.includes('fde'))
const editing = ref(false)
const title = ref('')
const description = ref('')
const version = ref('')
const html = ref('')
const python = ref('')
const runtimeDigest = ref('')
const equipmentIds = ref<string[]>([])
const reviewing = ref<Artifact>()
const preview = ref<Artifact>()
const jobs = ref<Artifact>()
const decision = ref<'publish'|'withdraw'>('publish')
const signature = ref('')
const busy = ref(false)
const error = ref('')
const message = ref<string | Message>('')
const validEquipment = computed(() => assets.value.filter(asset => asset.kind !== 'site'))
watch(() => scope.value.site_id, () => {
  reviewing.value = undefined
  preview.value = undefined
  jobs.value = undefined
  equipmentIds.value = []
  editing.value = false
  title.value = ''; description.value = ''; version.value = ''; html.value = ''; python.value = ''; runtimeDigest.value = ''; signature.value = ''
  message.value = ''; error.value = ''
})
async function register() {
  const site = scope.value.site_id
  const payload = { site_id: site, title: title.value.trim(), description: description.value, version: version.value.trim(), source_html: html.value, ...(python.value.trim() ? { source_python: python.value, ...(runtimeDigest.value.trim() ? { runtime_digest: runtimeDigest.value.trim() } : {}) } : {}), equipment_ids: equipmentIds.value }
  busy.value = true
  error.value = ''
  message.value = ''
  try {
    const item = await request<Artifact>('/artifacts','POST',payload)
    if (site !== scope.value.site_id) return
    message.value = notice('{title} taslak olarak kaydedildi.', { title: item.title })
    editing.value = false
    title.value = ''; description.value = ''; version.value = ''; html.value = ''; python.value = ''; runtimeDigest.value = ''; equipmentIds.value = []
    list.refresh()
  } catch (cause) { error.value = describeError(cause) }
  finally { busy.value = false }
}
function startReview(artifact: Artifact, choice: 'publish'|'withdraw') {
  decision.value = choice
  reviewing.value = artifact
  signature.value = ''
}
async function finishReview() {
  if (!reviewing.value) return
  const site = scope.value.site_id
  busy.value = true
  error.value = ''
  message.value = ''
  try {
    const item = await request<Artifact>('/artifacts/' + reviewing.value.id + '/review','POST',
      { decision: decision.value, digest: reviewing.value.digest, ...(signature.value.trim() ? { signature: signature.value.trim() } : {}) })
    if (site !== scope.value.site_id) return
    message.value = notice(item.status === 'published' ? '{title} yayımlandı.' : '{title} geri çekildi.', { title: item.title })
    reviewing.value = undefined
    if (preview.value?.id === item.id) preview.value = undefined
    if (jobs.value?.id === item.id) jobs.value = undefined
    list.refresh()
  } catch (cause) { error.value = describeError(cause) }
  finally { busy.value = false }
}
</script>

<template>
  <ModelGallery :sites="modelSites" />
  <AnomalyCaseLibrary :sites="caseLibrarySites" :equipment-id="caseLibraryEquipment" />
  <ArtifactGallery :sites="[{id:scope.site_id, name:session?.site_catalog?.[scope.site_id] || session?.enterprise || scope.site_id, roles, equipmentIds:session?.equipment_ids}]" />
  <div class="stack">
    <p v-if="error || list.error.value" class="notice error" role="alert">{{ t(error || list.error.value) }}</p>
    <p v-if="message" class="notice" role="status">{{ t(message) }}</p>
    <section class="panel">
      <div class="panel-head"><div><h2>{{ t('Paket kayıtları') }}</h2><p>{{ t('Sürümlü HTML arayüz adayları, kapsam incelemesi ve ayrı kökende önizleme') }}</p></div><button v-if="canSubmit" type="button" @click="editing = !editing"><FilePlus2 :size="15" />{{ editing ? t('Formu kapat') : t('Yeni taslak') }}</button></div>
      <form v-if="editing" class="panel-pad form-fields" @submit.prevent="register">
        <label>{{ t('Paket adı') }} <input v-model="title" maxlength="160" required /></label>
        <label>{{ t('Sürüm') }} <input v-model="version" placeholder="1.0.0" maxlength="60" required /></label>
        <label class="wide">{{ t('Açıklama') }} <input v-model="description" maxlength="1500" /></label>
        <label class="wide">{{ t('HTML içeriği') }} <textarea v-model="html" spellcheck="false" :placeholder="t('HTML belgesini yapıştırın')" required maxlength="250000"></textarea></label>
        <label class="wide">{{ t('Python işlevi (isteğe bağlı)') }} <textarea v-model="python" spellcheck="false" maxlength="120000"></textarea></label>
        <label v-if="python.trim()" class="wide">{{ t('Onaylı Python çalışma ortamının SHA-256 özeti') }} <input v-model="runtimeDigest" maxlength="64" pattern="[0-9a-f]{64}" spellcheck="false" /></label>
        <fieldset class="wide"><legend>{{ t('İstenen ekipman kapsamı') }}</legend><label v-for="asset in validEquipment" :key="asset.id" class="check"><input v-model="equipmentIds" :value="asset.id" type="checkbox" />{{ assetName(asset) }}</label></fieldset>
        <button type="submit" class="primary" :disabled="busy || !equipmentIds.length">{{ t('Taslağı kaydet') }}</button>
      </form>
      <p v-if="list.loading.value && !list.data.value" class="empty" role="status">{{ t('Paketler yükleniyor…') }}</p>
      <div v-if="list.data.value?.artifacts.length" class="table-wrap" tabindex="0" :aria-label="t('Arayüz paketleri')">
        <table>
          <thead><tr><th scope="col">{{ t('Paket / açıklama') }}</th><th scope="col">{{ t('Durum') }}</th><th scope="col">{{ t('Kaynak / zaman (UTC)') }}</th><th scope="col">{{ t('İşlemler') }}</th></tr></thead>
          <tbody><tr v-for="item in list.data.value.artifacts" :key="item.id">
            <td><strong>{{ item.title }}</strong><br /><span class="small muted">{{ item.description }}</span><details><summary>{{ t('İçerik özeti ve veri kapsamı') }}</summary><code>{{ item.digest }}</code><p>{{ item.equipment_ids.join(', ') || t('Ekipman yetkisi talep edilmedi.') }}</p></details></td>
            <td><span class="tag">{{ label(item.status) }} · {{ item.version }}</span></td>
            <td>{{ item.author }}<br /><small class="muted">{{ utc(item.created_at) }}</small><br v-if="item.has_python" /><small v-if="item.has_python" class="muted">{{ t('Python işlevi') }}</small></td>
            <td><div class="panel-actions">
              <button v-if="item.status !== 'withdrawn'" type="button" @click="preview = item">{{ t('Önizle') }} <ExternalLink :size="14" /></button>
              <button v-if="item.status === 'published' && item.has_python" type="button" @click="jobs = item">{{ t('Python işleri') }}</button>
              <button v-if="canReview && item.status !== 'published'" type="button" @click="startReview(item,'publish')">{{ t('Yayını incele') }}</button>
              <button v-if="canReview && item.status === 'published'" type="button" @click="startReview(item,'withdraw')">{{ t('Geri çekmeyi incele') }}</button>
            </div></td>
          </tr></tbody>
        </table>
      </div>
      <p v-else-if="!list.loading.value" class="empty">{{ t('Tesis için paket kaydı yok.') }}</p>
    </section>
    <section v-if="preview" class="panel">
      <div class="panel-head"><div><h2>{{ preview.title }}</h2><p>{{ t('Yalıtılmış önizleme ·') }} {{ label(preview.status) }}</p></div><button type="button" @click="preview = undefined">{{ t('Önizlemeyi kapat') }}</button></div>
      <div class="panel-pad"><ArtifactFrame :key="preview.id + preview.status" :id="preview.id" :title="preview.title" :status="preview.status" :digest="preview.digest" :equipment="preview.equipment_ids" /></div>
    </section>
    <section v-if="jobs" class="panel" :aria-label="t('Python işleri')">
      <div class="panel-head"><div><h2>{{ t('Python işleri') }}</h2><p>{{ jobs.title }} · {{ jobs.version }}</p></div><button type="button" @click="jobs = undefined">{{ t('İş panelini kapat') }}</button></div>
      <div class="panel-pad"><ArtifactJobs :key="jobs.id" :id="jobs.id" :digest="jobs.digest" :equipment="jobs.equipment_ids" /></div>
    </section>
    <section v-if="reviewing" class="panel">
      <div class="panel-head"><div><h2>{{ decision === 'publish' ? t('Yayın onayı') : t('Geri çekme onayı') }}</h2><p>{{ reviewing.title }} · {{ reviewing.version }}</p></div><PackageCheck :size="17" class="muted" /></div>
      <form class="panel-pad form-fields" @submit.prevent="finishReview">
        <p class="wide digest"><code>{{ reviewing.digest }}</code></p>
        <label v-if="decision === 'publish' && !session?.synthetic" class="wide">{{ t('Yayın işinin ayrık imzası') }} <input v-model="signature" required autocomplete="off" /></label>
        <div class="wide panel-actions"><button type="submit" class="primary" :disabled="busy">{{ decision === 'publish' ? t('Yayını onayla') : t('Geri çek') }}</button><button type="button" @click="reviewing = undefined">{{ t('Vazgeç') }}</button></div>
      </form>
    </section>
  </div>
</template>
<style scoped>
summary { font-size: var(--text-sm); cursor: pointer; margin-top: 6px; }
details code,.digest { overflow-wrap: anywhere; word-break: break-word; }
fieldset { border: 1px solid var(--line); border-radius: 7px; margin: 0; min-width: 0; }
legend { color: var(--dim); font-size: var(--text-sm); }
.check { display: inline-flex; gap: 5px; align-items: center; margin-right: 13px; }
.check input { min-height: 23px; accent-color: var(--accent); }
</style>
