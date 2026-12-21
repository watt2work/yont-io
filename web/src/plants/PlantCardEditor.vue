<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import { ApiError, describeError } from '../api'
import { useLoad } from '../context'
import { technologyName } from '../fleetMap'
import { t } from '../i18n'
import { theme } from '../preferences'
import { cardIcon, cardRequest, cardStyle, iconNames, type CardResult, type Person, type PlantCard, type CardEntry } from './cards'

const props = defineProps<{ entry: CardEntry; card: PlantCard & { category?: string }; categories?: string[] }>()
const emit = defineEmits<{ close: []; change: [card: PlantCard | null] }>()
const dialog = ref<HTMLDialogElement>()
const members = useLoad(signal => cardRequest<{ people: Person[] }>(props.entry.site.id, '/contributors', 'GET', undefined, signal))
const studyId = computed(() => 'studyId' in props.entry ? props.entry.studyId : undefined)
function fields(card: PlantCard & { category?: string }) {
  return {
    revision: card.revision, category: card.category || '', icon: card.icon, description: card.description, labels: card.labels.join(', '),
    primary: card.contributors[0]?.subject || '', secondary: card.contributors[1]?.subject || '',
    card_color: card.card_color, accent_color: card.accent_color,
  }
}
const draft = ref(fields(props.card))
const labels = computed(() => draft.value.labels.split(',').map(value => value.trim()).filter(Boolean))
const invalidLabels = computed(() => labels.value.length > 12 || labels.value.some(label => label.length > 40)
  || new Set(labels.value).size !== labels.value.length)
const people = computed(() => {
  const options = new Map(props.card.contributors.map(person => [person.subject, person]))
  for (const person of members.data.value?.people || []) options.set(person.subject, person)
  return [...options.values()]
})
const busy = ref(false)
const error = ref('')
const stale = ref(false)
const controller = new AbortController()
onMounted(() => dialog.value?.showModal())
onBeforeUnmount(() => { controller.abort(); dialog.value?.close() })

function primaryChanged() {
  if (!draft.value.primary || draft.value.primary === draft.value.secondary) draft.value.secondary = ''
}
async function save() {
  if (busy.value || invalidLabels.value || stale.value) return
  busy.value = true
  error.value = ''
  const { primary, secondary, category, ...value } = draft.value
  try {
    const result = await cardRequest<CardResult>(props.entry.site.id, '', 'PUT', {
      ...value, ...(studyId.value ? { category } : {}), labels: labels.value, contributors: [primary, secondary].filter(Boolean),
    }, controller.signal, studyId.value)
    if (!controller.signal.aborted) { emit('change', result.card); emit('close') }
  } catch (cause) {
    if (!controller.signal.aborted) {
      stale.value = cause instanceof ApiError && cause.status === 409
      error.value = stale.value ? 'Kart başka bir oturumda değişti.' : describeError(cause)
    }
  } finally { busy.value = false }
}
async function reload() {
  busy.value = true
  try {
    const result = await cardRequest<CardResult>(props.entry.site.id, '', 'GET', undefined, controller.signal, studyId.value)
    if (controller.signal.aborted) return
    emit('change', result.card)
    if (!result.card?.active) { emit('close'); return }
    draft.value = fields(result.card)
    members.refresh()
    stale.value = false
    error.value = ''
  } catch (cause) {
    if (!controller.signal.aborted) error.value = describeError(cause)
  } finally { busy.value = false }
}
</script>
<template>
  <dialog ref="dialog" class="plant-editor" aria-labelledby="plant-editor-title" @cancel.prevent="!busy && emit('close')">
    <form @submit.prevent="save">
      <header><h2 id="plant-editor-title">{{ t('Kartı düzenle') }}</h2>
        <button class="icon-button" type="button" :disabled="busy" :aria-label="t('Kapat')" @click="emit('close')"><X :size="18"/></button>
      </header>
      <div class="card-preview" :style="cardStyle(draft, entry.color)">
        <span class="preview-icon"><component :is="cardIcon(draft.icon, 'technology' in entry ? entry.technology : undefined)" :size="23"/></span>
        <div><strong>{{ entry.name }}</strong>
          <div class="preview-labels"><span>{{ 'studyId' in entry ? (draft.category || t('Kategorisiz')) : technologyName(entry.technology) }}</span><span v-for="(label,index) in labels" :key="index">{{ label }}</span></div>
        </div>
      </div>
      <div class="editor-fields">
        <label v-if="studyId" class="wide">{{ t('Kategori') }}
          <input :aria-label="t('Kategori')" v-model.trim="draft.category" list="study-categories" maxlength="64" :placeholder="t('Kategorisiz')"/>
          <datalist id="study-categories"><option v-for="category in categories" :key="category" :value="category"/></datalist>
        </label>
        <label>{{ t('İkon') }}<select v-model="draft.icon"><option v-for="(name, key) in iconNames" :key="key" :value="key">{{ t(studyId && key === 'auto' ? 'Otomatik' : name) }}</option></select></label>
        <label>{{ t('Etiketler (virgülle ayırın)') }}<input v-model="draft.labels" maxlength="510" :aria-invalid="invalidLabels"/></label>
        <p v-if="invalidLabels" class="field-error wide" role="alert">{{ t('En fazla 12 farklı etiket girin. Her etiket en fazla 40 karakter olabilir.') }}</p>
        <label class="wide">{{ t('Açıklama') }}<textarea v-model="draft.description" rows="3" maxlength="1000"/></label>
        <label>{{ t('Katkıda bulunan') }}
          <select v-model="draft.primary" @change="primaryChanged"><option value="">{{ t('Atanmamış') }}</option>
            <option v-for="person in people" :key="person.subject" :value="person.subject">{{ person.display_name }}</option>
          </select>
        </label>
        <label>{{ t('İkinci katkıda bulunan (isteğe bağlı)') }}
          <select v-model="draft.secondary" :disabled="!draft.primary"><option value="">{{ t('Atanmamış') }}</option>
            <option v-for="person in people.filter(p => p.subject !== draft.primary)" :key="person.subject" :value="person.subject">{{ person.display_name }}</option>
          </select>
        </label>
        <div v-if="members.error.value" class="notice error wide" role="alert">
          {{ t(members.error.value) }} <button type="button" @click="members.refresh()">{{ t('Yeniden dene') }}</button>
        </div>
        <div class="color-setting">
          <label>{{ t('Kart rengi') }}<input type="color" :value="draft.card_color || (theme === 'dark' ? '#14243c' : '#f3f7fe')"
            @input="draft.card_color = ($event.target as HTMLInputElement).value"/></label>
          <button type="button" :disabled="!draft.card_color" @click="draft.card_color = null">{{ t('Tema rengini kullan') }}</button>
        </div>
        <div class="color-setting">
          <label>{{ t('İkon ve etiket rengi') }}<input type="color" :value="draft.accent_color || entry.color"
            @input="draft.accent_color = ($event.target as HTMLInputElement).value"/></label>
          <button type="button" :disabled="!draft.accent_color" @click="draft.accent_color = null">{{ t(studyId ? 'Varsayılan rengi kullan' : 'Teknoloji rengini kullan') }}</button>
        </div>
      </div>
      <p v-if="error" class="notice error" role="alert">{{ t(error) }}
        <button v-if="stale" type="button" :disabled="busy" @click="reload">{{ t('Güncel kartı yükle') }}</button>
      </p>
      <footer><button type="button" :disabled="busy" @click="emit('close')">{{ t('Vazgeç') }}</button>
        <button type="submit" class="primary" :disabled="busy || invalidLabels || stale">{{ t('Kaydet') }}</button></footer>
    </form>
  </dialog>
</template>
<style scoped>
.plant-editor {margin:auto;width:min(536px,calc(100vw - 24px));max-height:90dvh;overflow:auto;padding:0;border:1px solid var(--control-line);border-radius:12px;background:var(--panel);color:var(--text);box-shadow:0 12px 48px #07102155}
.plant-editor::backdrop {background:#071223b0}
.plant-editor form {padding:clamp(14px,3vw,24px)}
.plant-editor header,.plant-editor footer,.card-preview,.color-setting {display:flex;align-items:center;gap:10px}
.plant-editor header {justify-content:space-between}.plant-editor h2 {font-size:var(--text-2xl)}
.card-preview {padding:12px;margin:12px 0 18px;border:1px solid var(--line);border-radius:8px;color:var(--card-ink);background:var(--card-surface);overflow-wrap:anywhere}
.preview-icon,.preview-labels span {color:var(--card-accent);background:color-mix(in srgb,var(--badge-surface) 90%,var(--card-accent));border-radius:4px}
.preview-icon {display:grid;place-items:center;width:36px;height:36px;flex:none}
.preview-labels {display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.preview-labels span {padding:1px 6px;font-size:var(--text-xs)}
.editor-fields {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.editor-fields .wide {grid-column:1/-1}
.editor-fields input,.editor-fields select,.editor-fields textarea {width:100%}
.editor-fields textarea {min-height:68px}
.field-error {font-size:var(--text-sm);color:var(--danger)}
.color-setting {align-items:end;flex-wrap:wrap;gap:3px 5px}.color-setting label {width:100%}.color-setting input {padding:3px;height:34px}
.color-setting button {font-size:var(--text-xs);min-height:27px;padding:2px 0;color:var(--dim);background:transparent;border:0;text-decoration:underline}
.plant-editor footer {justify-content:flex-end;margin-top:20px}
@media(max-width:420px){.editor-fields {grid-template-columns:minmax(0,1fr);gap:10px}}
</style>
