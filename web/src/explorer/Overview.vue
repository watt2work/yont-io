<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  Download,
  Layers3,
} from 'lucide-vue-next'
import { number } from '../api'
import { technologyName } from '../fleetMap'
import { t } from '../i18n'
import { overviewHeading, type OverviewCaptions, type Unit } from './model'
import { saveSheet } from './workbook'
const props = defineProps<{
  units: Unit[]
  columns: string[]
  captions?: OverviewCaptions
  partial?: boolean
}>()
const emit = defineEmits<{
  drill: [tab: 'tags' | 'alarms', filter: { tech?: string; plant?: string; unit?: string }]
  count: [rows: number]
}>()
type Group = {
  key: string
  level: 'technology' | 'plant' | 'unit' | 'total'
  parent: string[]
  name: string
  filter: { tech?: string; plant?: string; unit?: string }
  cells: Record<string, string | number | null>
}
const closed = ref(new Set<string>()),
  error = ref('')
const narrowScreen = window.matchMedia('(max-width: 650px)')
const compact = ref(narrowScreen.matches)
function resize() {
  compact.value = narrowScreen.matches
}
onMounted(() => narrowScreen.addEventListener('change', resize))
onBeforeUnmount(() => narrowScreen.removeEventListener('change', resize))
const hierarchy = ['technology', 'plant', 'unit']
const numericColumns = ['units', 'tags', 'alarms', 'capacity']
const metrics = ['alarms', 'tags']
const shownColumns = computed(() =>
  compact.value
    ? [
        ...props.columns.filter((k) => metrics.includes(k)),
        ...props.columns.filter((k) => !metrics.includes(k) && !hierarchy.includes(k)),
      ]
    : props.columns,
)
const heading = (key: string) => overviewHeading(key, props.captions)
function sum(rows: Unit[]) {
  const capacity = rows.filter((r) => r.capacity != null)
  return {
    units: rows.reduce((n, r) => n + r.units, 0),
    capacity: capacity.length ? capacity.reduce((n, r) => n + r.capacity!, 0) : null,
    alarms: rows.reduce((n, r) => n + r.alarms, 0),
    tags: rows.reduce((n, r) => n + r.tags, 0),
  }
}
const groups = computed(() => {
  const result: Group[] = []
  const techs = new Map<string, Map<string, Unit[]>>()
  for (const row of props.units) {
    const plants = techs.get(row.technology) || new Map<string, Unit[]>()
    const group = plants.get(row.site) || []
    group.push(row)
    plants.set(row.site, group)
    techs.set(row.technology, plants)
  }
  for (const [tech, plants] of [...techs].sort(([a], [b]) =>
    technologyName(a).localeCompare(technologyName(b)),
  )) {
    const tk = JSON.stringify([tech]),
      name = technologyName(tech)
    result.push({
      key: tk,
      parent: [],
      level: 'technology',
      name,
      filter: { tech },
      cells: { technology: name, ...sum([...plants.values()].flat()) },
    })
    for (const [plant, rows] of [...plants].sort((a, b) => a[1][0].plant.localeCompare(b[1][0].plant))) {
      const pk = JSON.stringify([tech, plant]),
        p = rows[0].plant,
        vendors = [...new Set(rows.map((r) => r.vendor).filter(Boolean))]
      result.push({
        key: pk,
        parent: [tk],
        level: 'plant',
        name: p,
        filter: { tech, plant },
        cells: { plant: p, vendor: vendors.join(', '), ...sum(rows) },
      })
      for (const r of rows.filter((r) => r.equipment).sort((a, b) => a.unit.localeCompare(b.unit))) {
        result.push({
          key: JSON.stringify([tech, plant, r.equipment]),
          parent: [tk, pk],
          level: 'unit',
          name: r.unit,
          filter: { tech, plant, unit: r.equipment },
          cells: {
            unit: r.unit,
            vendor: r.vendor,
            units: r.units,
            capacity: r.capacity,
            alarms: r.alarms,
            tags: r.tags,
          },
        })
      }
    }
  }
  result.push({
    key: 'total',
    parent: [],
    level: 'total',
    name: t(props.partial ? 'Kısmi toplam' : 'Genel toplam'),
    filter: {},
    cells: sum(props.units),
  })
  return result
})
const shown = computed(() => groups.value.filter((g) => g.parent.every((p) => !closed.value.has(p))))
watch(
  () => shown.value.length,
  (n) => emit('count', n),
  { immediate: true },
)
const hasToggle = (g: Group) => g.level === 'technology' || g.level === 'plant'
function toggle(key: string) {
  const next = new Set(closed.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  closed.value = next
}
function cell(g: Group, k: string) {
  if (
    g.level === 'total' &&
    k === props.columns.find((c) => ['technology', 'plant', 'vendor', 'unit'].includes(c))
  )
    return g.name
  return g.cells[k]
}
async function exportTable() {
  const groupColumn = hierarchy.some((k) => !props.columns.includes(k))
  try {
    await saveSheet({
      name: 'Overview',
      headers: [...(groupColumn ? [t('Gruplama')] : []), ...props.columns.map(heading)],
      rows: groups.value.map((g) => [
        ...(groupColumn ? [g.name] : []),
        ...props.columns.map((k) => cell(g, k) ?? null),
      ]),
      outline: groups.value.map((g) => g.parent.length),
    })
  } catch {
    error.value = t('Excel dosyası oluşturulamadı.')
  }
}
</script>
<template>
  <section class="exp-panel">
    <div class="exp-panel-heading">
      <div>
        <Layers3 :size="19" />
        <h2>{{ t('Tesis envanteri') }}</h2>
      </div>
      <span class="exp-summary"
        >{{ t('Tesisler') }} {{ new Set(units.map((r) => r.site)).size }} · {{ t('Üniteler') }}
        {{ sum(units).units }}</span
      >
    </div>
    <div class="exp-toolbar">
      <button type="button" @click="closed = new Set()"><ChevronsUpDown :size="15" />{{ t('Tümünü genişlet') }}</button>
      <button type="button" @click="closed = new Set(groups.filter(hasToggle).map((g) => g.key))">
        <ChevronsDownUp :size="15" />{{ t('Tümünü daralt') }}
      </button>
      <button type="button" class="exp-end" @click="exportTable"><Download :size="15" />{{ t('Excel’e aktar') }}</button>
    </div>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
    <div class="table-wrap" tabindex="0">
      <table class="exp-overview" :aria-label="t('Tesis envanteri')">
        <thead>
          <tr>
            <th :aria-label="t('Gruplama')">
              <template v-if="compact">{{ t('Gruplama') }}</template>
            </th>
            <th v-for="k in shownColumns" :key="k" :class="{ 'exp-numeric': numericColumns.includes(k) }">{{ heading(k) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="g in shown"
            :key="g.key"
            :data-level="g.level"
            :data-module-site="g.level === 'plant' ? g.filter.plant : undefined"
          >
            <td>
              <div class="exp-group">
                <button type="button"
                  v-if="hasToggle(g)"
                  class="exp-icon"
                  :aria-label="g.name"
                  :aria-expanded="!closed.has(g.key)"
                  @click="toggle(g.key)"
                >
                  <component :is="closed.has(g.key) ? ChevronRight : ChevronDown" :size="16" />
                </button>
                <span
                  v-if="
                    compact ||
                    (g.level === 'total'
                      ? !columns.some((k) => ['technology', 'plant', 'unit', 'vendor'].includes(k))
                      : !columns.includes(g.level))
                  "
                  :title="g.name"
                  >{{ g.name }}</span
                >
              </div>
            </td>
            <td
              v-for="k in shownColumns"
              :key="k"
              :class="{ 'exp-numeric': numericColumns.includes(k) }"
            >
              <template v-if="k === 'tags' || k === 'alarms'"
                ><span>{{ g.cells[k] }}</span
                ><button type="button"
                  class="exp-count-link"
                  :aria-label="g.name + ' · ' + heading(k) + ' (' + g.cells[k] + ')'"
                  @click="emit('drill', k, g.filter)"
                >
                  <ArrowUpRight :size="14" /></button
              ></template>
              <template v-else>{{
                k === 'capacity' ? number(g.cells[k] as number | null, 2) : compact ? g.cells[k] : cell(g, k)
              }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
