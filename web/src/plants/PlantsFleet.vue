<script setup lang="ts">
import FeedbackLauncher from '../feedback/Launcher.vue'
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { ArrowUpRight, Box, Layers3, X } from 'lucide-vue-next'
import { number } from '../api'
import { useLoad } from '../context'
import { generationUnits, isStorage, readCatalog, readUnitPower, technologyColor, technologyName, usable } from '../fleetMap'
import { t } from '../i18n'
import { local, settingsKey } from '../landing'
import type { FleetColumn } from '../fleetColumns'
import { hasModule, type PlatformSite } from '../platform'
import { locale } from '../preferences'
import PlantCards from './PlantCards.vue'
import type { PlantEntry } from './cards'
const props = defineProps<{ sites: PlatformSite[]; loading: boolean; atlasPicker?: boolean; page?: boolean }>()
const emit = defineEmits<{ close: []; pick: [site: string, equipment?: string] }>()
const query = ref('')
const clock = ref(Date.now())
const settings = inject(settingsKey)!
const columns = computed(() => settings.fleetColumns.value.filter(column => column.visible))
const showPower = computed(() => columns.value.some(column => column.field === 'now'))
const catalogs = useLoad(signal => Promise.all(props.sites.map(site => readCatalog(site.id, signal))))
const inventory = computed(() => props.sites.map(site => {
  const catalog = catalogs.data.value?.find(entry => entry.id === site.id)
  const assets = catalog?.assets || []
  const plant = assets.find(asset => asset.kind === 'site' || asset.id === site.id)
  const units = generationUnits(site.id, site.name, assets)
  return { site, plant, units, error: catalog?.error, pending: !catalog }
}))

const series = useLoad(signal => {
  const at = Date.now()
  clock.value = at
  const units = showPower.value ? inventory.value.flatMap(row => row.units) : []
  return readUnitPower(units, at, signal, false)
})
const allRows = computed(() => inventory.value.map(row => {
    const readings = row.units.map(unit => series.data.value?.[unit.key]?.sample)
    const valid = readings.length > 0 && readings.every(sample => usable(sample, clock.value, 'MW'))
    const generators = row.units.filter(unit => !isStorage(unit))
    const hasCapacities = generators.length > 0 && generators.every(unit => unit.capacity !== null)
    const installed = row.plant?.capacity_mw ?? (hasCapacities ? generators.reduce((mw, unit) => mw + unit.capacity!, 0) : null)
    return {
      ...row, name: row.plant?.name || row.site.name, installed,
      category: row.plant?.technology || row.units[0]?.technology || 'unknown',
      now: valid ? readings.reduce((mw, sample) => mw + sample!.normalized_value!, 0) : null,
    }
}))
const rows = computed(() => {
  const search = query.value.trim().toLocaleLowerCase(locale.value)
  return allRows.value.filter(row => (row.name + ' ' + technologyName(row.category)).toLocaleLowerCase(locale.value).includes(search))
})

const numeric = (column: FleetColumn) => ['units', 'now', 'installed'].includes(column.field) || column.format === 'number'

const cardEntries = computed<PlantEntry[]>(() => rows.value.map(row => ({
  site: row.site, name: row.name, technology: row.category,
  color: technologyColor(row.category, settings.mapColors.value),
  twin: hasModule(row.site, 'plants') ? { name: 'plants', query: { site: row.site.id, equipment: row.units[0]?.asset.id } } : null,
})))

function pick(row: (typeof rows.value)[number]) {
  emit('pick', row.site.id, row.units[0]?.asset.id)
}
function value(row: (typeof rows.value)[number], column: FleetColumn) {
  switch (column.field) {
    case 'plant': return row.name
    case 'category': return technologyName(row.category)
    case 'commissioned': return row.plant?.commissioned || '—'
    case 'units': return row.error || row.pending ? '—' : number(row.units.length)
    case 'now': return number(row.now)
    case 'installed': return number(row.installed)
  }
  const attributes = row.plant?.attributes
  const key = column.field.slice('attr.'.length)
  if (!attributes || !Object.hasOwn(attributes, key) || attributes[key] == null) return '—'
  const raw = attributes[key]
  if (column.format === 'number' && (typeof raw !== 'number' || !Number.isFinite(raw))) return '—'
  if (column.format === 'date' && (typeof raw !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(raw))) return '—'
  return (typeof raw === 'number' ? number(raw) : String(raw)) + (column.unit ? ' ' + column.unit : '')
}

// A column nobody has a value for is hidden until some row has one. Hidden only once the data has settled,
// so columns do not flicker while the catalogue and the live power are still loading.
const settled = computed(() => !props.loading && !catalogs.loading.value && (!showPower.value || !series.loading.value || series.data.value != null))
function filled(row: (typeof rows.value)[number], column: FleetColumn) {
  if (column.field === 'atlas' || column.field === 'twin') return props.atlasPicker || hasModule(row.site, column.field === 'atlas' ? 'atlas' : 'plants')
  return !['', '—'].includes(value(row, column))
}
const shown = computed(() => !settled.value ? columns.value : columns.value.filter(column =>
  column.field === 'plant' || (props.atlasPicker && column.field === 'atlas') || allRows.value.some(row => filled(row, column))))

let timer: number
function refresh() {
  if (showPower.value && !document.hidden && !series.loading.value) series.refresh()
}
onMounted(() => {
  timer = window.setInterval(refresh, 5000)
  document.addEventListener('visibilitychange', refresh)
})
onBeforeUnmount(() => {
  clearInterval(timer)
  document.removeEventListener('visibilitychange', refresh)
})
</script>
<template>
  <section class="plants-directory" :class="{ 'plants-page': page }" :aria-label="page ? 'Plants' : undefined">
      <header v-if="!page"><div><h2 id="fleet-plant-title">Plants</h2><p>{{ t('Tesis filosu') }} · {{ inventory.length }}</p></div><div class="panel-actions"><FeedbackLauncher module="plants"/><button type="button" class="icon-button" :aria-label="t('Kapat')" @click="emit('close')"><X :size="18"/></button></div></header>
      <div class="plants-toolbar">
        <label class="plant-filter"><input v-model="query" type="search" :aria-label="t('Tesis veya teknoloji ara')" :placeholder="t('Tesis veya teknoloji ara')"/></label>
        <p v-if="page" class="plants-count">{{ t('Tesis filosu') }} · {{ inventory.length }}</p>
      </div>
      <div class="plants-table-wrap" role="region" :aria-label="t('Tesis filosu')" tabindex="0"><table><thead><tr><th v-for="col in shown" :key="col.field" scope="col" :class="{ num: numeric(col) }">{{ local(col.label) }}</th><th v-if="atlasPicker && !columns.some(c=>c.field==='plant' || c.field==='atlas')" scope="col">Atlas</th></tr></thead>
        <tbody><tr v-for="row in rows" :key="row.site.id" :data-fleet-site="row.site.id">
          <td v-for="col in shown" :key="col.field" :data-label="local(col.label)" :data-field="col.field" :class="{ num: numeric(col) }">
            <button v-if="atlasPicker && (col.field==='plant' || col.field==='atlas')" type="button" class="plant-target" @click="pick(row)"
              :aria-label="col.field==='plant' ? row.name : t('Tesise uç')+' · '+row.name">{{ col.field==='plant' ? row.name : t('Tesise uç') }}<ArrowUpRight :size="13"/></button>
            <template v-else-if="col.field === 'atlas' || col.field === 'twin'">
              <RouterLink v-if="hasModule(row.site,col.field === 'atlas' ? 'atlas' : 'plants')" class="plant-target" :aria-label="local(col.label)+' · '+row.name"
                :to="{name:col.field === 'atlas' ? 'atlas':'plants',query:{site:row.site.id,equipment:row.units[0]?.asset.id}}"><component :is="col.field === 'atlas' ? Layers3 : Box" :size="15"/><ArrowUpRight :size="12"/></RouterLink>
              <span v-else>—</span>
            </template>
            <template v-else><i v-if="col.field === 'category'" class="plant-tech" :style="{background:technologyColor(row.category,settings.mapColors.value)}"/>{{ value(row,col) }}</template>
            <small v-if="col.field === 'plant' && row.error">{{ t(row.error) }}</small>
          </td>
          <td v-if="atlasPicker && !columns.some(c=>c.field==='plant' || c.field==='atlas')"><button type="button" @click="pick(row)">{{ t('Tesise uç') }} · {{ row.name }}</button></td>
        </tr></tbody></table>
        <p v-if="!rows.length" class="empty" role="status">{{ t(loading || catalogs.loading.value ? 'Tesisler yükleniyor…' : 'Eşleşen konum yok.') }}</p>
      </div>
      <p v-if="shown.some(column => column.field === 'now')" class="plant-note">{{ t('Anlık güç, ünitelerin net aktif gücüdür. Batarya şarjı düşülür, deşarjı eklenir. Güncel ölçüm eksikse değer boş gösterilir.') }}</p>
      <PlantCards v-if="!atlasPicker" :sites="sites" :entries="cardEntries" />
  </section>
</template>
<style scoped>
.plants-directory { padding:clamp(14px,2vw,25px); }
.plants-directory.plants-page { padding:0; }
.plants-toolbar { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }
.plants-count { margin:0; color:var(--dim); font-size:var(--text-base); }
.plants-page .plants-table-wrap { border:1px solid var(--line); border-radius:6px; background:var(--panel); }
.plants-directory.plants-page table { font-size:var(--text-base); }
.plants-directory.plants-page th, .plants-directory.plants-page td { padding:10px 14px; }
.plants-directory.plants-page th { background:var(--sidebar); }
.plants-directory.plants-page tbody tr:last-child td { border-bottom:0; }
.plants-directory header { display:flex; align-items:start; justify-content:space-between; }
.plants-directory h2 { font-size:var(--text-2xl); letter-spacing:-.04em; }
.plants-directory header p,.plant-note { color:var(--dim); font-size:var(--text-sm); }
.plant-filter { display:block; margin:14px 0; width:min(100%,320px); }.plant-filter input {width:100%;}
.plants-table-wrap { overflow:auto; }.plants-directory table { width:100%; border-collapse:collapse; font-size:var(--text-base); }
.plants-directory th.num,.plants-directory td.num { text-align:right; font-variant-numeric:tabular-nums; }
.plants-directory th,.plants-directory td { padding:10px 8px; text-align:left; white-space:nowrap; border-bottom:1px solid var(--line); }
.plants-directory th { font-size:var(--text-sm); color:var(--dim); }.plants-directory td:first-child { font-weight:650; }
.plants-directory td small { display:block; color:var(--dim); font-weight:400; }.plant-note { margin-top:13px; }
.plant-target { color:var(--accent); display:inline-flex; gap:4px; align-items:center; padding:5px; border-radius:4px; }
.plant-tech { display:inline-block; width:9px;height:9px;border-radius:50%; margin-right:5px; }.plant-target:hover { background:var(--tint); }
@media(max-width:720px) {
    .plants-directory th,.plants-directory td {padding:8px 6px;}
  .plants-directory th:first-child,.plants-directory td:first-child {position:sticky;left:0;background:var(--panel);}
  .plants-directory [data-field=plant] {max-width:34vw;white-space:normal;}
}
</style>
