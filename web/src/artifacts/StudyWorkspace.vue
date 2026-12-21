<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Code2, Eye, X } from 'lucide-vue-next'
import { request } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'

const props = defineProps<{ id: string; site: string; title: string; filename: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const file = ref('')
const showSource = ref(false)
const opened = useLoad(signal => {
  const query = new URLSearchParams({ site_id: props.site })
  if (file.value) query.set('file', file.value)
  return request<{ files: { name: string; size: number }[]; name: string; document: string | null;
    image: string | null; source: string | null; limited: boolean }>(
    '/artifact-cards/' + encodeURIComponent(props.id) + '/workspace?' + query, 'GET', undefined, signal, props.site)
})
const page = computed(() => opened.data.value)
const options = ref<{name: string; size: number}[]>([])
watch(page, value => { if (value) options.value = value.files })
const policy = "default-src 'none'; script-src 'unsafe-inline' data:; style-src 'unsafe-inline' data:; img-src data:; font-src data:; media-src data:; form-action 'none'; base-uri 'none'; frame-src 'none'; worker-src 'none'"
const document = computed(() => {
  if (page.value?.document == null) return ''
  return '<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' + policy
    + '"><meta name="referrer" content="no-referrer">' + page.value.document
})
function selectFile(event: Event) {
  file.value = (event.target as HTMLSelectElement).value
  showSource.value = false
}
onMounted(() => dialog.value?.showModal())
</script>
<template>
  <dialog ref="dialog" class="study-workspace" :aria-label="title" @cancel.prevent="emit('close')">
    <header><div><h2>{{ title }}</h2><span class="muted small">{{ filename }}</span></div>
      <button type="button" class="icon-button" :aria-label="t('Kapat')" @click="emit('close')"><X :size="20"/></button>
    </header>
    <div class="study-tools">
      <label>{{ t('Dosya') }} <select :value="file || page?.name" @change="selectFile">
        <option v-for="item in options" :key="item.name" :value="item.name">{{ item.name }}</option>
      </select></label>
      <div v-if="page?.source != null && (document || page.image)" class="panel-actions">
        <button type="button" :aria-pressed="!showSource" @click="showSource = false"><Eye :size="15"/>{{ t('Önizleme') }}</button>
        <button type="button" :aria-pressed="showSource" @click="showSource = true"><Code2 :size="15"/>{{ t('Kaynak kodu') }}</button>
      </div>
    </div>
    <p v-if="opened.error.value" class="notice error" role="alert">{{ t(opened.error.value) }} <button type="button" @click="opened.refresh">{{ t('Yeniden dene') }}</button></p>
    <p v-else-if="!page" class="empty" role="status">{{ t('Çalışma açılıyor…') }}</p>
    <template v-else>
      <p v-if="page.limited" class="notice">{{ t('Bu dosya önizleme sınırını aşıyor.') }}</p>
      <iframe v-if="document && !showSource" :key="page.name" :title="t('{title} önizlemesi', { title })" :srcdoc="document"
        sandbox="allow-scripts" referrerpolicy="no-referrer" allow="camera 'none'; microphone 'none'; geolocation 'none'"></iframe>
      <div v-else-if="page.image && !showSource" class="study-image"><img :src="page.image" :alt="page.name"/></div>
      <pre v-else-if="page.source != null" class="study-source" tabindex="0">{{ page.source }}</pre>
      <p v-else-if="!page.limited" class="empty">{{ t('Bu dosya için önizleme yok.') }}</p>
    </template>
  </dialog>
</template>
<style scoped>
.study-workspace {box-sizing:border-box;width:min(1100px,calc(100vw - 24px));max-width:100%;height:min(82dvh,900px);max-height:96dvh;margin:auto;padding:0;border:1px solid var(--control-line);border-radius:12px;background:var(--panel);color:var(--text)}
.study-workspace[open] {display:flex;flex-direction:column}.study-workspace::backdrop {background:#071223b0}
header,.study-tools {display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 16px;border-bottom:1px solid var(--line)}
header h2 {margin:0;overflow-wrap:anywhere}.study-tools {flex-wrap:wrap}.study-tools label {max-width:100%;min-width:0}
.study-tools select {max-width:100%}.study-tools button[aria-pressed=true] {color:var(--accent);border-color:var(--accent)}
iframe,.study-image,.study-source {flex:1;min-height:0;margin:0;border:0;width:100%}
iframe {background:white}.study-image,.study-source {overflow:auto;padding:14px}.study-image img {max-width:100%;height:auto}
.study-source {white-space:pre-wrap;overflow-wrap:anywhere;tab-size:2;font:var(--text-base)/1.55 var(--mono,monospace)}.notice {margin:10px 12px}
</style>
