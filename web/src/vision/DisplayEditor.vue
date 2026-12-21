<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  Component,
  Eye,
  Grid2X2,
  Layers3,
  LayoutTemplate,
  ListTree,
  PanelsTopLeft,
  Plus,
  Redo2,
  Save,
  Undo2,
} from 'lucide-vue-next'
import { ApiError, describeError, type Asset } from '../api'
import { message, t, type Message } from '../i18n'
import { boardName } from '../navigation'
import {
  blank,
  copy,
  dataAssets,
  designOf,
  folderPaths,
  kinds,
  layoutTemplate,
  maxWidgets,
  place,
  visionApi,
  widget,
  type Design,
  type Display,
  type Kind,
  type Library,
  type Widget,
} from './model'
import DisplayCanvas from './DisplayCanvas.vue'
import DisplayInspector from './DisplayInspector.vue'
import KioskFrame from './KioskFrame.vue'
const ImportDisplay = defineAsyncComponent(() => import('./ImportDisplay.vue'))
const props = defineProps<{
  site: string
  id: string
  mode: 'new' | 'edit' | 'import'
  folder: string
  assets: Asset[]
  equipment: string
}>()
const emit = defineEmits<{ close: [] }>()
const route = useRoute(),
  router = useRouter()
const draft = ref<Design>(blank(props.folder)),
  revision = ref(0),
  baseline = ref(''),
  selected = ref(''),
  ready = ref(false),
  busy = ref(false)
const error = ref(''),
  notice = ref<Message | string>(''),
  conflict = ref(false),
  preview = ref(false),
  importing = ref(false)
const folders = ref<string[]>([]),
  panel = ref<'widgets' | 'layers'>('widgets'),
  tick = ref(0)
const active = computed(() => draft.value.cards.find((c) => c.id === selected.value))
const equipment = computed(() => {
  const list = dataAssets(props.assets)
  return list.find((a) => a.id === props.equipment) || list[0]
})
const snapshot = computed(() => JSON.stringify(draft.value)),
  dirty = computed(() => ready.value && baseline.value !== snapshot.value)
const undoStack = ref<string[]>([]),
  redoStack = ref<string[]>([])
let previous = '',
  timer: number | undefined,
  recording = true
function commit() {
  window.clearTimeout(timer)
  if (recording && previous && previous !== snapshot.value) {
    undoStack.value = [...undoStack.value.slice(-39), previous]
    redoStack.value = []
    previous = snapshot.value
  }
}
watch(snapshot, () => {
  if (ready.value && recording) {
    window.clearTimeout(timer)
    timer = window.setTimeout(commit, 300)
  }
})
function beginGeometryChange() {
  commit()
  recording = false
}
function finishGeometryChange() {
  recording = true
  commit()
}
function restoreFrom(direction: 'undo' | 'redo') {
  commit()
  const [stack, other] =
    direction === 'undo' ? [undoStack.value, redoStack.value] : [redoStack.value, undoStack.value]
  const state = stack.pop()
  if (!state) return
  other.push(snapshot.value)
  previous = state
  draft.value = JSON.parse(state)
  selected.value = ''
}
function baselineFor(doc: Design) {
  draft.value = designOf(doc)
  baseline.value = snapshot.value
  previous = snapshot.value
  undoStack.value = []
  redoStack.value = []
  selected.value = ''
}
const controller = new AbortController()
async function load() {
  ready.value = false
  error.value = ''
  notice.value = ''
  conflict.value = false
  try {
    const lib = await visionApi<Library>(props.site, '/displays', 'GET', undefined, controller.signal)
    if (controller.signal.aborted) return
    folders.value = folderPaths([...lib.folders, ...lib.displays.map((d) => d.folder)])
    if (props.mode === 'edit' || revision.value || lib.displays.some((d) => d.id === props.id)) {
      const d = await visionApi<Display>(props.site, '/displays/' + props.id, 'GET', undefined, controller.signal)
      if (!d.editable) throw new ApiError(403, 'Bu işlem için yetkiniz yok.')
      baselineFor(d)
      revision.value = d.revision
      await visionApi(props.site, '/displays/' + props.id + '/visit', 'POST', undefined, controller.signal)
    } else {
      if (!lib.can_create) throw new ApiError(403, 'Bu işlem için yetkiniz yok.')
      baselineFor(blank(props.folder))
      importing.value = props.mode === 'import'
    }
    if (!controller.signal.aborted) ready.value = true
  } catch (e) {
    if (!controller.signal.aborted) error.value = describeError(e)
  }
}
function add(kind: Kind) {
  if (draft.value.cards.length >= maxWidgets || (kind !== 'note' && !equipment.value)) return
  const c = widget(kind, equipment.value)
  place(c, draft.value.cards)
  draft.value.cards.push(c)
  selected.value = c.id
}
function duplicate() {
  if (!active.value || draft.value.cards.length >= maxWidgets) return
  const c = copy(active.value)
  c.id = crypto.randomUUID()
  place(c, draft.value.cards)
  draft.value.cards.push(c)
  selected.value = c.id
}
function remove() {
  draft.value.cards = draft.value.cards.filter((c) => c.id !== selected.value)
  selected.value = ''
}
function geometry(id: string, patch: Partial<Widget>) {
  const c = draft.value.cards.find((item) => item.id === id)
  if (c) Object.assign(c, patch)
}
function template(type: 'shift' | 'equipment') {
  if (!equipment.value || draft.value.cards.length) return
  draft.value.cards = layoutTemplate(type, equipment.value)
  if (draft.value.title === t('Adsız ekran'))
    draft.value.title = t(type === 'shift' ? 'Vardiya devri' : 'Ekipman özeti')
  selected.value = ''
}
function imported(design: Design) {
  design.folder = draft.value.folder
  draft.value = design
  selected.value = ''
  importing.value = false
}
async function save() {
  if (busy.value || !ready.value) return
  error.value = ''
  notice.value = ''
  if (
    !draft.value.title.trim() ||
    draft.value.cards.some(
      (c) =>
        !c.title.trim() ||
        (c.kind === 'gauge' &&
          !(Number.isFinite(c.minimum) && Number.isFinite(c.maximum) && c.minimum < c.maximum)),
    )
  ) {
    error.value = 'Ekran ve bileşen başlıklarını, gösterge alt ve üst sınırlarını kontrol edin.'
    return
  }
  busy.value = true
  try {
    const d = await visionApi<Display>(
      props.site,
      '/displays/' + props.id,
      'PUT',
      { ...draft.value, revision: revision.value },
      controller.signal,
    )
    if (controller.signal.aborted) return
    const isNew = !revision.value
    draft.value = designOf(d)
    baseline.value = snapshot.value
    revision.value = d.revision
    conflict.value = false
    if (isNew) {
      await router.replace({
        name: 'vision',
        query: { ...route.query, mode: 'edit', display: props.id, folder: undefined },
      })
      await visionApi(props.site, '/displays/' + props.id + '/visit', 'POST', undefined, controller.signal)
    }
    notice.value = message('Ekran kaydedildi (revizyon {revision}).', { revision: d.revision })
  } catch (e) {
    if (!controller.signal.aborted) {
      error.value = describeError(e)
      conflict.value = e instanceof ApiError && e.status === 409
    }
  } finally {
    busy.value = false
  }
}
function mayLeave() {
  return !busy.value && (!dirty.value || window.confirm(t('Kaydedilmemiş değişikliklerden vazgeçilsin mi?')))
}
function unload(e: BeforeUnloadEvent) {
  if (dirty.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}
onBeforeRouteLeave(() => mayLeave())
onBeforeRouteUpdate(
  (to) =>
    (to.query.display === props.id && to.query.site === props.site && to.query.mode === 'edit' && !dirty.value) ||
    mayLeave(),
)
function reload() {
  if (!dirty.value || window.confirm(t('Kaydedilmemiş değişikliklerden vazgeçilsin mi?'))) void load()
}
let polling: number | undefined
watch(preview, (show) => {
  window.clearInterval(polling)
  if (show) {
    tick.value++
    polling = window.setInterval(() => {
      if (!document.hidden) tick.value++
    }, draft.value.refresh_seconds * 1000)
  }
})
onMounted(() => {
  void load()
  window.addEventListener('beforeunload', unload)
})
onBeforeUnmount(() => {
  controller.abort()
  recording = false
  window.clearTimeout(timer)
  window.clearInterval(polling)
  window.removeEventListener('beforeunload', unload)
})
</script>
<template>
  <div class="vd-editor">
    <header class="vd-toolbar">
      <div class="vd-editor-title">
        <button type="button" :aria-label="t('Ekranlara dön')" :title="t('Ekranlara dön')" @click="emit('close')">
          <ArrowLeft />
        </button>
        <div>
          <small>{{ t('Ekran tasarımcısı') }}</small>
          <h2>{{ boardName(draft.title) || t('Adsız ekran') }}</h2>
        </div>
      </div>
      <div v-if="ready" class="vd-actions">
        <small v-if="dirty">{{ t('Kaydedilmedi') }}</small
        ><button type="button" @click="preview = true"><Eye />{{ t('Önizleme') }}</button>
        <button type="button" class="primary" :disabled="busy || conflict" @click="save">
          <Save />{{ t('Ekranı kaydet') }}
        </button>
      </div>
    </header>
    <p v-if="error" class="notice error" role="alert">
      {{ t(error) }}
      <button type="button" v-if="!ready || conflict" @click="reload">
        {{ t(conflict ? 'Son sürümü yükle' : 'Yeniden dene') }}
      </button>
    </p>
    <p v-if="notice" class="notice" role="status">{{ t(notice) }}</p>
    <p v-if="!ready && !error" class="notice" role="status">{{ t('Pano yükleniyor…') }}</p>
    <fieldset v-if="ready" class="vd-editor-body" :disabled="busy">
      <aside class="vd-toolbox">
        <nav class="vd-segment vd-wide">
          <button type="button" :aria-pressed="panel === 'widgets'" @click="panel = 'widgets'">
            <Component />{{ t('Bileşenler') }}</button
          ><button type="button" :aria-pressed="panel === 'layers'" @click="panel = 'layers'">
            <Layers3 />{{ t('Katmanlar') }}
          </button>
        </nav>
        <div v-if="panel === 'widgets'" class="vd-tool-list">
          <button type="button"
            v-for="(kind, key) in kinds"
            :key="key"
            :disabled="draft.cards.length >= maxWidgets || (key !== 'note' && !equipment)"
            @click="add(key)"
          >
            <component :is="kind.icon" />{{ t(kind.label) }}<Plus :size="13" />
          </button>
        </div>
        <div v-else class="vd-tool-list">
          <button type="button" @click="selected = ''"><PanelsTopLeft />{{ t('Ekran özellikleri') }}</button>
          <button type="button" v-for="c in draft.cards" :key="c.id" :aria-pressed="selected === c.id" @click="selected = c.id">
            <component :is="kinds[c.kind].icon" />{{ c.title }}
          </button>
        </div>
        <section v-if="panel === 'widgets' && !draft.cards.length && equipment" class="vd-template-list">
          <h2><LayoutTemplate :size="16" />{{ t('Şablonlar') }}</h2>
          <button type="button" @click="template('equipment')">{{ t('Ekipman özeti') }}</button
          ><button type="button" @click="template('shift')">{{ t('Vardiya devri') }}</button>
        </section>
      </aside>
      <div class="vd-workarea">
        <div class="vd-canvas-tools">
          <span><Grid2X2 :size="14" />{{ t('12 kolonlu tuval') }}</span>
          <div class="vd-segment">
            <button type="button"
              :disabled="!undoStack.length && previous === snapshot"
              :aria-label="t('Düzenlemeyi geri al')"
              :title="t('Düzenlemeyi geri al')"
              @click="restoreFrom('undo')"
            >
              <Undo2 :size="15" />
            </button>
            <button type="button"
              :disabled="!redoStack.length"
              :aria-label="t('Yinele')"
              :title="t('Yinele')"
              @click="restoreFrom('redo')"
            >
              <Redo2 :size="15" />
            </button>
          </div>
          <button type="button"
            class="vd-canvas-settings"
            :title="t('Ekran özellikleri')"
            :aria-label="t('Ekran özellikleri')"
            @click="selected = ''"
          >
            <ListTree :size="16" />
          </button>
        </div>
        <DisplayCanvas
          :design="draft"
          :site="site"
          :selected="selected"
          editing
          @select="selected = $event"
          @geometry="geometry"
          @gesture-start="beginGeometryChange"
          @gesture-end="finishGeometryChange"
        />
      </div>
      <DisplayInspector
        :design="draft"
        :selected="active"
        :assets="assets"
        :folders="folders"
        :duplicate-allowed="draft.cards.length < maxWidgets"
        @select-display="selected = ''"
        @select-widget="selected = active?.id || draft.cards.at(-1)?.id || ''"
        @duplicate="duplicate"
        @remove="remove"
      />
    </fieldset>
    <ImportDisplay
      v-if="importing"
      :assets="assets"
      @apply="imported"
      @close="emit('close')"
    />
    <KioskFrame v-if="preview" :title="boardName(draft.title)" :context="t('Önizleme')" @close="preview = false">
      <DisplayCanvas :site="site" :design="draft" :tick="tick"
    /></KioskFrame>
  </div>
</template>
