<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { request } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { assetName } from '../navigation'
import { pollExplorer, rowKey, type Catalog, type Row } from './model'
import Grid from './Grid.vue'
const props = defineProps<{ catalogs: Catalog[]; records?: string[] }>()
const emit = defineEmits<{ count: [n: number] }>()
const entity = ref('alarm'),
  pages = ref(1),
  selected = ref<string[]>([])
const scope = computed(() => JSON.stringify([props.catalogs.map((c) => c.site_id), props.records]))
watch([entity, scope], () => {
  pages.value = 1
  selected.value = []
})
const listing = useLoad(async (signal) => {
  const [sites, keys] = JSON.parse(scope.value) as [string[], string[] | undefined]
  const groups = sites.flatMap((site) => {
    if (!keys?.length) return [{ site, id: '' }]
    return keys
      .map((k) => JSON.parse(k) as [string, string])
      .filter(([s]) => s === site)
      .map(([, id]) => ({ site, id }))
  })
  const kind = entity.value,
    through = pages.value
  return Promise.all(
    groups.map(async ({ site, id }) => {
      const items: Row[] = []
      let more = true
      for (let page = 0; page < through && more; page++) {
        const q = new URLSearchParams({ entity: kind, offset: String(page * 100), limit: '100' })
        if (id) q.set('record', id)
        const result = await request<{ items: Row[]; more: boolean }>(
          '/explorer/history?' + q,
          'GET',
          undefined,
          signal,
          site,
        )
        items.push(...result.items.map((r) => ({ ...r, site_id: site, key: rowKey(site, r.id) })))
        more = result.more
      }
      return { items, more }
    }),
  )
})
pollExplorer(listing.refresh, () => listing.loading.value)
const rows = computed(
  () =>
    listing.data.value
      ?.flatMap((g) => g.items)
      .map((r): Row => {
        const c = props.catalogs.find((c) => c.site_id === r.site_id)
        return {
          ...r,
          plant: c?.plant || r.site_id,
          unit: assetName(c?.assets.find((a) => a.id === r.equipment_id)) || r.equipment_id,
        }
      })
      .sort((a, b) => String(b.changed_at).localeCompare(String(a.changed_at))) || [],
)
</script>
<template>
  <div>
    <p v-if="listing.error.value" class="notice error" role="alert">{{ t(listing.error.value) }}</p>
    <Grid
      kind="changelog"
      :title="t('Değişiklik günlüğü')"
      :rows="rows"
      :selected="selected"
      @select="selected = $event"
      @count="emit('count', $event)"
    >
      <template #heading
        ><select v-if="!records?.length" v-model="entity" :aria-label="t('Kayıt türü')">
          <option value="alarm">{{ t('Alarmlar') }}</option>
          <option value="tag">{{ t('Tagler') }}</option>
          <option value="request">{{ t('Alarm talepleri') }}</option>
        </select></template
      > </Grid
    ><button type="button"
      v-if="listing.data.value?.some((g) => g.more)"
      :disabled="listing.loading.value"
      @click="pages++"
    >
      {{ t('Daha eski kayıtları yükle') }}
    </button>
  </div>
</template>
