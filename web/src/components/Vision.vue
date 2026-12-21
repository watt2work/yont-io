<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { describeError } from '../api'
import { useScope } from '../context'
import { t } from '../i18n'
import DisplayLibrary from '../vision/DisplayLibrary.vue'
import DisplayEditor from '../vision/DisplayEditor.vue'
import DisplayViewer from '../vision/DisplayViewer.vue'
import { visionApi, type Site } from '../vision/model'
import '../vision/vision.css'
const props = defineProps<{ sites?: Site[] }>()
const route = useRoute(),
  router = useRouter()
const { siteId, siteAsset, assets, equipment } = useScope()
const sites = computed(() =>
  siteId.value ? [{ id: siteId.value, name: siteAsset.value?.name || siteId.value }] : props.sites || [],
)
const mode = computed(() =>
  route.query.mode === 'edit'
    ? 'edit'
    : route.query.mode === 'new'
      ? 'new'
      : route.query.mode === 'import'
        ? 'import'
        : 'view',
)
const id = computed(() => (typeof route.query.display === 'string' ? route.query.display : ''))
const folder = computed(() => (typeof route.query.folder === 'string' ? route.query.folder : ''))
const newId = ref(crypto.randomUUID()),
  error = ref('')
const isNew = computed(() => mode.value === 'new' || mode.value === 'import')
const studio = computed(() => siteId.value && (isNew.value || Boolean(id.value)))
watch(studio, (open) => {
  if (!open) newId.value = crypto.randomUUID()
})
function back() {
  return router.push({
    name: 'vision',
    query: { site: route.query.library === 'all' ? undefined : siteId.value || undefined },
  })
}
function edit() {
  return router.replace({
    name: 'vision',
    query: { ...route.query, folder: undefined, mode: 'edit', display: id.value || newId.value },
  })
}
watch(
  () => [siteId.value, route.query.owner] as const,
  async ([site, owner], _, cleanup) => {
    error.value = ''
    if (!site || typeof owner !== 'string' || !owner || id.value) return
    const ctrl = new AbortController()
    cleanup(() => ctrl.abort())
    try {
      const d = await visionApi<{ id: string }>(
        site,
        '?owner=' + encodeURIComponent(owner),
        'GET',
        undefined,
        ctrl.signal,
      )
      if (!ctrl.signal.aborted)
        await router.replace({ name: 'vision', query: { site, display: d.id, mode: 'view' } })
    } catch (e) {
      if (!ctrl.signal.aborted) error.value = describeError(e)
    }
  },
  { immediate: true },
)
</script>
<template>
  <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
  <DisplayLibrary v-if="!studio" :sites="sites" :scoped="Boolean(siteId)" />
  <DisplayViewer
    v-else-if="mode === 'view'"
    :key="siteId + id"
    :site="siteId"
    :id="id"
    @close="back"
    @edit="edit"
  />
  <DisplayEditor
    v-else
    :key="siteId + (id || newId)"
    :site="siteId"
    :id="id || newId"
    :folder="folder"
    :mode="mode"
    :assets="assets"
    :equipment="equipment"
    @close="back"
  />
</template>
