<script setup lang="ts">
import { message as notice, t, type Message } from '../i18n'
import { language } from '../preferences'
import { roleLabel } from '../navigation'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { BookOpen, Search, Sparkles } from 'lucide-vue-next'
import { describeError, number, request, session, type Scope } from '../api'

type DocumentMatch = { id: string; title: string; body: string; revision: number; score: number }
type Citation = { id: string; type: string; source?: string; revision: number }
const props = defineProps<{ scope: Scope; alarmId?: string }>()
const query = ref('')
const task = ref('search')
const pending = ref(false)
const error = ref('')
const matches = ref<DocumentMatch[] | null>(null)
const answer = ref('')
const citations = ref<Citation[]>([])
const revision = ref('')
const dimensions = ref<number>()
const permissions = computed(() => session.value?.roles ?? [])
const canCode = computed(() => permissions.value.some(role => ['author','fde'].includes(role)))
const documentOpen = ref(false)
const documentTitle = ref('')
const documentBody = ref('')
const documentRoles = ref<string[]>([])
const documentBusy = ref(false)
const documentMessage = ref<string | Message>('')
let controller: AbortController | undefined
function clear() {
  answer.value = ''; citations.value = []; revision.value = ''; matches.value = null; dimensions.value = undefined; error.value = ''
}
watch(() => [props.scope.site_id,props.scope.equipment_id], () => {
  controller?.abort()
  pending.value = false
  query.value = ''
  documentOpen.value = false
  documentTitle.value = ''
  documentBody.value = ''
  documentRoles.value = []
  documentMessage.value = ''
  clear()
})
onBeforeUnmount(() => controller?.abort())
function fillEvidence() {
  query.value = props.alarmId ? t('Alarm {id} için kayıtlı bakım kanıtını ve son ölçümleri karşılaştır.', { id: props.alarmId }) : t('Bu ekipmanın bakım belgelerini ve son ölçümlerini karşılaştır.')
  task.value = 'generate'
}
async function addDocument() {
  const scope = {...props.scope}
  documentBusy.value = true
  documentMessage.value = ''
  error.value = ''
  try {
    const result = await request<{ id: string; revision: number }>('/ai/documents','POST',{
      ...scope, title: documentTitle.value.trim(), body: documentBody.value.trim(), allowed_roles: documentRoles.value,
    })
    if (scope.site_id !== props.scope.site_id || scope.equipment_id !== props.scope.equipment_id) return
    documentMessage.value = notice('Kanıt belgesi kaydedildi. Revizyon {revision}.', { revision: result.revision })
    documentTitle.value = ''
    documentBody.value = ''
    documentRoles.value = []
    documentOpen.value = false
  } catch (cause) { error.value = describeError(cause) }
  finally { documentBusy.value = false }
}
async function submit() {
  const text = query.value.trim()
  if (!text) return
  controller?.abort()
  const current = new AbortController()
  controller = current
  pending.value = true
  clear()
  try {
    if (task.value === 'search') {
      const result = await request<{ results: DocumentMatch[]; dimension: number; model_revision: string }>('/ai/search','POST',{ ...props.scope, query: text, limit: 5 },current.signal)
      if (current.signal.aborted) return
      matches.value = result.results
      revision.value = result.model_revision
      dimensions.value = result.dimension
    } else {
      const result = await request<{ draft: string; sources: Citation[]; model_revision: string }>('/ai/ask','POST',
        { ...props.scope, query: text, limit: 5, task: task.value, language: language.value }, current.signal)
      if (current.signal.aborted) return
      if (!result.draft || !result.draft.trim()) {
        error.value = 'Yerel model boş bir taslak döndürdü.'
        return
      }
      answer.value = result.draft
      citations.value = result.sources
      revision.value = result.model_revision
    }
  } catch (cause) {
    if (!current.signal.aborted) error.value = describeError(cause)
  } finally {
    if (controller === current) pending.value = false
  }
}
</script>
<template>
  <section class="panel" :aria-label="t('Yetkili AI kanıt araması')">
    <div class="panel-head"><div><h2>{{ t('Yetkili AI kanıt araması') }}</h2><p>{{ t('Ekipmana bağlı belgeler ve ölçümler ·') }} {{ scope.equipment_id }}</p></div><button v-if="canCode" type="button" :aria-expanded="documentOpen" @click="documentOpen = !documentOpen"><BookOpen :size="16" />{{ documentOpen ? t('Belge formunu kapat') : t('Kanıt belgesi ekle') }}</button></div>
    <form v-if="documentOpen && canCode" class="panel-pad form-fields" @submit.prevent="addDocument">
      <label>{{ t('Belge başlığı') }} <input v-model="documentTitle" required maxlength="240" /></label>
      <fieldset><legend>{{ t('Belgeyi okuyabilecek roller') }}</legend>
        <p class="small muted">{{ t('Rol seçilmezse tesis ve ekipman kapsamı geçerlidir.') }}</p>
        <label v-for="role in permissions" :key="role" class="document-role"><input v-model="documentRoles" type="checkbox" :value="role" />{{ roleLabel(role) }}</label>
      </fieldset>
      <label class="wide">{{ t('Bakım belgesi metni') }} <textarea v-model="documentBody" required maxlength="8000"></textarea></label>
      <button type="submit" class="primary" :disabled="documentBusy">{{ documentBusy ? t('Dizinleniyor…') : t('Kanıt belgesini kaydet') }}</button>
    </form>
    <p v-if="documentMessage" class="notice" role="status">{{ t(documentMessage) }}</p>
    <form class="panel-pad form-fields" @submit.prevent="submit">
      <label>{{ t('İşlem') }} <select v-model="task"><option value="search">{{ t('Bakım belgesi ara') }}</option><option value="generate">{{ t('Kanıta dayalı açıklama taslağı') }}</option><option v-if="canCode" value="code">{{ t('İnceleme için kod taslağı') }}</option></select></label>
      <label>{{ t('Sorgu') }} <input v-model="query" required maxlength="2000" /></label>
      <div class="panel-actions">
        <button type="submit" class="primary" :disabled="pending"><component :is="task === 'search' ? Search : Sparkles" :size="15" />{{ pending ? t('Çalışıyor…') : t('Gönder') }}</button>
        <button v-if="alarmId" type="button" @click="fillEvidence">{{ t('Alarm bağlamını kullan') }}</button>
      </div>
    </form>
    <p v-if="pending" class="empty" role="status">{{ t('Yerel modelin yanıtı bekleniyor…') }}</p>
    <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
    <div v-if="matches" class="panel-pad stack">
      <p class="small muted">{{ t('Model revizyonu') }} <code>{{ revision }}</code> · {{ dimensions }} {{ t('boyut') }}</p>
      <p v-if="!matches.length" class="small muted">{{ t('Yetkili kaynaklar arasında eşleşme bulunamadı.') }}</p>
      <details v-for="match in matches" :key="match.id">
        <summary>{{ match.title }} {{ t('· Revizyon') }} {{ match.revision }} {{ t('· Benzerlik') }} {{ number(match.score,3) }}</summary>
        <p class="evidence-body">{{ match.body }}</p>
      </details>
    </div>
    <div v-if="answer" class="panel-pad stack">
      <h3>{{ t('İnceleme taslağı') }}</h3>
      <p class="evidence-body">{{ answer }}</p>
      <p class="small muted">{{ t('Model revizyonu') }} <code>{{ revision }}</code></p>
      <ul v-if="citations.length" class="sources">
        <li v-for="source in citations" :key="source.id + source.revision"><span>{{ source.type === 'document' ? t('Belge') : source.source }} </span><code>{{ source.id }}</code> {{ t('· Revizyon') }} {{ source.revision }}</li>
      </ul>
    </div>
  </section>
</template>
<style scoped>
fieldset { border: 1px solid var(--line); border-radius: 7px; margin: 0; min-width: 0; }
legend { font-size: var(--text-sm); color: var(--dim); }
.document-role { display: inline-flex; align-items: center; margin-right: 7px; }
.document-role input { min-height: 20px; accent-color: var(--accent); }
.evidence-body { white-space: pre-wrap; overflow-wrap: anywhere; color: var(--text); font-size: var(--text-base); }
.sources { margin: 0; padding-left: 20px; color: var(--dim); font-size: var(--text-sm); overflow-wrap: anywhere; }
summary { margin-bottom: 6px; font-size: var(--text-base); cursor: pointer; }
</style>
