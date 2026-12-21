<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChevronRight, CircleCheck, Radio, TriangleAlert, X } from 'lucide-vue-next'
import { describeError, identity, request } from '../api'
import { useLoad, useScope } from '../context'
import { t } from '../i18n'
import { queryList } from '../explorer/model'
import {
  base,
  byNewest,
  categories,
  columns,
  datePreset,
  defaultColumns,
  format,
  readPref,
  rowKey,
  tr,
  writePref,
  type Arrival,
  type Category,
  type Checkpoints,
  type Column,
  type Cursor,
  type Filters,
  type Page,
  type Row,
  type Site,
  type WindowFilter,
} from './model'
import { useSound } from './sound'
import SoundMenu from './SoundMenu.vue'
import EventDialog from './EventDialog.vue'
import EventsCategories from './EventsCategories.vue'
import EventsFilters from './EventsFilters.vue'
import EventsList from './EventsList.vue'
import EventsTabs from './EventsTabs.vue'
import { type Tab, tabs } from './tabs'
import Reports from './Reports.vue'
import ReportViews from './ReportViews.vue'
import ShadowPanel from '../artifacts/hydro/ShadowPanel.vue'
import { allowsCfbView, useCfbAccess } from '../artifacts/cfb/monitor'
import CfbMonitorPanel from './CfbMonitorPanel.vue'
import './events.css'

const props = defineProps<{ sites: Site[]; incomplete?: boolean }>(),
  route = useRoute(),
  router = useRouter(),
  { assets } = useScope()
const tab = computed(() => tabs.find(([id]) => id === route.query.tab)?.[0] || 'events')
const modelTab = computed(() => tab.value === 'hydro-models' || tab.value === 'cfb-models')
const key = 'yont-io.events.' + encodeURIComponent(identity.value?.subject || '')
const player = useSound(key + '.sound')
const storedCols = readPref<unknown>(key + '.columns', defaultColumns)
const visible = ref<Column[]>(
  Array.isArray(storedCols) ? columns.filter((c) => storedCols.includes(c)) : defaultColumns.slice(),
)
if (!visible.value.includes('event')) visible.value.unshift('event')
const group = ref<Column | ''>(''),
  sidebar = ref(readPref(key + '.sidebar', true)),
  catOpen = ref(readPref(key + '.catOpen', true))
const menu = ref<'' | 'columns' | 'sound'>('')
const category = ref<Category>('all'),
  searchInput = ref(''),
  search = ref(''),
  live = ref(true)
const initialPreset = route.query.rule ? '30d' : 'today'
const preset = ref(initialPreset),
  initial = datePreset(initialPreset),
  from = ref(initial[0]),
  to = ref(initial[1]),
  covers = ref<'started' | 'overlap'>('overlap')
const limit = ref(25),
  cursors = ref<(Cursor | null)[]>([null]),
  page = computed(() => cursors.value.length)
const valid = computed(() => Boolean(from.value && to.value && from.value < to.value))
const siteId = computed(() => (typeof route.query.site === 'string' ? route.query.site : ''))
const equipment = computed(() => (typeof route.query.equipment === 'string' ? route.query.equipment : ''))
const cfbScope = useCfbAccess(() => props.sites, () => allowsCfbView(siteId.value, equipment.value))
const units = computed(() => assets.value.filter((a) => a.kind !== 'site'))
const ruleFilter = computed(() => {
  if (!route.query.rule) return undefined
  const map = new Map<string, string[]>()
  for (const value of queryList(route.query.rule)) {
    try {
      const [site, id] = JSON.parse(value)
      if (typeof site === 'string' && typeof id === 'string') map.set(site, [...(map.get(site) || []), id])
    } catch {
      /* Invalid bookmarks match no events. */
    }
  }
  return map
})
const targets = computed(() =>
  props.sites.filter(
    (s) => (!siteId.value || s.id === siteId.value) && (!ruleFilter.value || ruleFilter.value.has(s.id)),
  ),
)
const targetKey = computed(() =>
  targets.value
    .map((s) => s.id)
    .sort()
    .join('|'),
)
function filters(site: string): Filters {
  return {
    category: category.value,
    covers: covers.value,
    search: search.value,
    equipment: equipment.value,
    ...(ruleFilter.value ? { rules: ruleFilter.value.get(site) || [] } : {}),
  }
}
function query(site: string): WindowFilter {
  return {
    ...filters(site),
    start: new Date(from.value + 'Z').toISOString(),
    end: new Date(to.value + 'Z').toISOString(),
  }
}
const filterKey = computed(() =>
  JSON.stringify([
    targetKey.value,
    equipment.value,
    route.query.rule,
    from.value,
    to.value,
    covers.value,
    category.value,
    search.value,
    limit.value,
  ]),
)
watch(
  filterKey,
  () => {
    cursors.value = [null]
  },
  { flush: 'sync' },
)
const message = ref(''),
  actionError = ref(''),
  liveError = ref(''),
  logError = ref('')
const workAbort = new AbortController()
async function log(action: string, detail = '', sites = targets.value) {
  try {
    await Promise.all(
      sites.map((s) =>
        request(
          base + '/activity',
          'POST',
          { action, detail, equipment: equipment.value },
          workAbort.signal,
          s.id,
        ),
      ),
    )
    logError.value = ''
  } catch (e) {
    if (!workAbort.signal.aborted) logError.value = describeError(e)
  }
}
function selectTab(id: Tab) {
  menu.value = ''
  void log('tab', id)
  void router.replace({ query: { ...route.query, tab: id === 'events' ? undefined : id } })
}
function choosePreset(value: string) {
  preset.value = value
  if (value !== 'custom') {
    const [a, b] = datePreset(value)
    from.value = a
    to.value = b
  }
  void log('filters', value)
}
function manualTime() {
  preset.value = 'custom'
  void log('filters', from.value + ' — ' + to.value + ' UTC')
}
function setSearch() {
  search.value = searchInput.value.trim()
  void log('filters', search.value)
}
function setCategory(id: Category) {
  category.value = id
  void log('categories', id)
}
function choosePlant(id: string) {
  void router.replace({ query: { ...route.query, site: id || undefined, equipment: undefined } })
  void log('filters', 'plant ' + (id || '*'), id ? props.sites.filter((s) => s.id === id) : props.sites)
}
function chooseUnit(id: string) {
  void router.replace({ query: { ...route.query, equipment: id || undefined } })
  void log('filters', 'unit ' + (id || '*'))
}
function toggleSidebar() {
  sidebar.value = !sidebar.value
  writePref(key + '.sidebar', sidebar.value)
  void log('categories', sidebar.value ? 'show' : 'hide')
}
function toggleSection() {
  catOpen.value = !catOpen.value
  writePref(key + '.catOpen', catOpen.value)
  void log('categories', catOpen.value ? 'expand' : 'collapse')
}
function toggleColumn(id: Column) {
  visible.value = visible.value.includes(id)
    ? visible.value.filter((c) => c !== id)
    : columns.filter((c) => c === id || visible.value.includes(c))
  writePref(key + '.columns', visible.value)
  void log('columns', visible.value.join(', '))
}
function attend() {
  searchInput.value = ''
  search.value = ''
  covers.value = 'overlap'
  choosePreset('today')
  setCategory('attention')
  if (tab.value !== 'events') selectTab('events')
}
function outside(e: PointerEvent) {
  if (!(e.target as Element)?.closest('.ev-menu')) menu.value = ''
}
function closeMenuOnEscape(e: KeyboardEvent) {
  if (e.key === 'Escape') menu.value = ''
}
const listing = useLoad(async (signal) => {
  if (tab.value !== 'events' || !valid.value) return []
  const before = cursors.value.at(-1),
    take = limit.value
  return Promise.all(
    targets.value.map(async (site) => {
      try {
        return {
          site,
          page: await request<Page>(
            base + '/list',
            'POST',
            { ...query(site.id), before, limit: take },
            signal,
            site.id,
          ),
          error: '',
        }
      } catch (e) {
        return { site, page: null, error: describeError(e) }
      }
    }),
  )
})
const failures = computed(() => listing.data.value?.filter((s) => s.error) || [])
const rows = computed(() =>
  (listing.data.value || [])
    .flatMap((s) => s.page?.items || [])
    .sort(byNewest)
    .slice(0, limit.value),
)
const counts = computed(
  () =>
    Object.fromEntries(
      (Object.keys(categories) as Category[]).map((c) => [
        c,
        (listing.data.value || []).reduce((n, s) => n + (s.page?.counts[c] || 0), 0),
      ]),
    ) as Record<Category, number>,
)
const countAvailable = computed(() => listing.data.value?.some((s) => s.page) ?? false)
const partial = computed(() => props.incomplete || failures.value.length > 0)
const attention = computed(() => (listing.data.value || []).reduce((n, s) => n + (s.page?.attention || 0), 0))
const total = computed(() => counts.value[category.value])
const hasNext = computed(() => {
  const sites = listing.data.value || []
  return (
    sites.some((s) => s.page?.more) ||
    sites.reduce((n, s) => n + (s.page?.items.length || 0), 0) > limit.value
  )
})
const grouped = computed(() => {
  const groups = new Map<string, Row[]>()
  for (const row of rows.value) {
    const name = group.value ? format(group.value, row[group.value]) : ''
    groups.set(name, [...(groups.get(name) || []), row])
  }
  return groups
})
function previous() {
  cursors.value.pop()
  void log('page', String(page.value))
}
function next() {
  const last = rows.value.at(-1)
  if (last) {
    cursors.value.push({ site_id: last.site_id, alarm_id: last.alarm_id, opened_at: last.opened_at })
    void log('page', String(page.value))
  }
}
const latestKey = ref(''),
  highlightKey = ref('')
const newOpenings = new Set<string>()
let highlightTimer: number | undefined
function highlight(id: string) {
  highlightKey.value = id
  clearTimeout(highlightTimer)
  highlightTimer = window.setTimeout(() => (highlightKey.value = ''), 6500)
}
watch(rows, (list) => {
  if (page.value !== 1 || !list.length) return
  const first = rowKey(list[0])
  if (!latestKey.value || newOpenings.has(first)) highlight(first)
  latestKey.value = first
  newOpenings.clear()
})
const checkpoints = new Map<string, Checkpoints>()
let pulseAbort: AbortController | undefined, poll: number | undefined
function resetPulse() {
  pulseAbort?.abort()
  pulseAbort = undefined
  checkpoints.clear()
  newOpenings.clear()
  liveError.value = ''
}
async function update() {
  if (modelTab.value || !live.value || pulseAbort || !targets.value.length) return
  if (preset.value !== 'custom') {
    const [a, b] = datePreset(preset.value)
    from.value = a
    to.value = b
  }
  const controller = new AbortController()
  pulseAbort = controller
  const batch = await Promise.all(
    targets.value.map(async (site) => {
      const old = checkpoints.get(site.id)
      try {
        const data = await request<{ checkpoints: Checkpoints; arrivals: Arrival[] }>(
          base + '/pulse',
          'POST',
          { equipment: equipment.value, checkpoints: old ?? null },
          controller.signal,
          site.id,
        )
        return { site, old, data, error: '' }
      } catch (e) {
        return { site, old, data: null, error: describeError(e) }
      }
    }),
  )
  if (controller.signal.aborted) return
  const arrivals: Arrival[] = []
  let changed = false
  for (const { site, old, data } of batch) {
    if (!data) continue
    if (
      !old ||
      Object.entries(data.checkpoints).some(
        ([k, v]) => old[k]?.seq !== v.seq || old[k]?.generation !== v.generation,
      ) ||
      Object.keys(old).length !== Object.keys(data.checkpoints).length
    )
      changed = true
    checkpoints.set(site.id, data.checkpoints)
    arrivals.push(...data.arrivals)
    if (page.value === 1 && tab.value === 'events') {
      for (const item of data.arrivals) newOpenings.add(site.id + '/' + item.alarm_id)
    }
  }
  liveError.value = batch
    .filter((s) => s.error)
    .map((s) => s.site.name + ' · ' + t(s.error))
    .join(' / ')
  if (tab.value === 'events' && (changed || failures.value.length)) listing.refresh()
  player.notify(arrivals)
  pulseAbort = undefined
}
watch(
  [targetKey, equipment, live, modelTab],
  () => {
    resetPulse()
    if (live.value) void update()
  },
  { flush: 'post' },
)
function toggleLive() {
  live.value = !live.value
  void log('live', live.value ? 'on' : 'off')
}
const currentTime = ref(Date.now())
function tick() {
  currentTime.value = Date.now()
  void update()
}
onMounted(() => {
  void log('tab', tab.value)
  void update()
  poll = window.setInterval(tick, 4000)
  document.addEventListener('visibilitychange', tick)
  document.addEventListener('pointerdown', outside)
  document.addEventListener('keydown', closeMenuOnEscape)
})
onBeforeUnmount(() => {
  resetPulse()
  workAbort.abort()
  clearInterval(poll)
  clearTimeout(highlightTimer)
  document.removeEventListener('visibilitychange', tick)
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('keydown', closeMenuOnEscape)
})
const dialog = ref<{ mode: 'analysis' | 'history' | 'comment'; row: Row }>()
const pending = ref(new Set<string>()),
  attempts = new Map<string, string>()
function actionable(row: Row) {
  return targets.value
    .find((s) => s.id === row.site_id)
    ?.roles.some((r) => ['operator', 'maintenance', 'admin'].includes(r))
}
async function act(row: Row, kind: 'favorite' | 'watch' | 'acknowledge') {
  const k = rowKey(row) + kind
  if (pending.value.has(k)) return
  pending.value.add(k)
  actionError.value = ''
  message.value = ''
  try {
    if (kind === 'acknowledge') {
      const id = attempts.get(k) || crypto.randomUUID()
      attempts.set(k, id)
      const r = await request<{ status: string }>(
        '/events/' + row.alarm_id + '/actions',
        'POST',
        { action_id: id, site_id: row.site_id, action: kind, details: {} },
        workAbort.signal,
        row.site_id,
      )
      if (r.status === 'confirmed') {
        attempts.delete(k)
        message.value = tr('Alarm acknowledged.', 'Alarm onaylandı.')
      } else
        message.value = tr(
          'Awaiting journal confirmation. You can retry this acknowledgement.',
          'Kalıcı onay bekleniyor. Aynı onayı tekrar gönderebilirsiniz.',
        )
    } else
      await request(
        base + '/' + row.alarm_id + '/mark',
        'PUT',
        { kind, enabled: !(kind === 'watch' ? row.watched : row.favorite) },
        workAbort.signal,
        row.site_id,
      )
    listing.refresh()
  } catch (e) {
    if (!workAbort.signal.aborted) actionError.value = describeError(e)
  } finally {
    pending.value.delete(k)
  }
}
function actionLabel(row: Row, kind: string) {
  return kind + ' · ' + format('event', row.event)
}
function displayed(row: Row, c: Column) {
  if (c === 'duration' && row.state === 'open' && live.value)
    return format(c, (currentTime.value - Date.parse(row.opened_at)) / 1000)
  return format(c, row[c])
}
const pageTotal = computed(() => Math.max(1, Math.ceil(total.value / limit.value)))
watch(
  () => [listing.loading.value, rows.value.length, page.value] as const,
  ([loading, count, n]) => {
    if (tab.value === 'events' && !loading && !count && n > 1 && !failures.value.length) cursors.value.pop()
  },
)
</script>
<template>
  <div class="ev-console">
    <EventsTabs :tab="tab" :cfb-enabled="Boolean(cfbScope)" @select="selectTab" />
    <ShadowPanel v-if="tab === 'hydro-models'" :sites="sites" />
    <CfbMonitorPanel v-else-if="tab === 'cfb-models'" :scope="cfbScope" />
    <template v-else>
    <div class="ev-controls">
      <EventsFilters
        v-model:from="from"
        v-model:to="to"
        v-model:covers="covers"
        v-model:search-input="searchInput"
        v-model:group="group"
        v-model:menu="menu"
        :tab="tab"
        :preset="preset"
        :live="live"
        :site-id="siteId"
        :equipment="equipment"
        :sites="sites"
        :units="units"
        :category="category"
        :visible="visible"
        :player="player"
        @manual-time="manualTime"
        @choose-preset="choosePreset"
        @toggle-live="toggleLive"
        @search="setSearch"
        @choose-plant="choosePlant"
        @choose-unit="chooseUnit"
        @set-category="setCategory"
        @toggle-column="toggleColumn"
        @log="log"
      />
    </div>
    <div v-if="ruleFilter" class="ev-rule-filter">
      <h2>{{ t('Seçili alarmların olayları') }}</h2>
      <button type="button" @click="router.replace({ query: { ...route.query, rule: undefined } })">
        <X :size="13" />{{ tr('Clear', 'Temizle') }}
      </button>
    </div>
    <p v-if="!valid && tab !== 'reports'" class="notice error" role="alert">
      {{
        tr(
          'Choose an end later than the start (UTC).',
          'Başlangıçtan sonra gelen bir bitiş zamanı seçin (UTC).',
        )
      }}
    </p>
    <template v-if="tab === 'events'">
      <button type="button"
        class="ev-attention"
        :class="{ urgent: attention > 0 }"
        :disabled="!countAvailable"
        @click="attend"
      >
        <component :is="attention ? TriangleAlert : countAvailable ? CircleCheck : Radio" :size="17" />
        <strong v-if="countAvailable"
          >{{ attention }}
          {{
            tr(attention === 1 ? 'alarm needs attention' : 'alarms need attention', 'alarm dikkat bekliyor')
          }}</strong
        >
        <strong v-else>{{
          listing.loading.value
            ? tr('Checking alarms…', 'Alarmlar kontrol ediliyor…')
            : tr('Alarm count unavailable', 'Alarm sayısı alınamadı')
        }}</strong>
        <small v-if="partial && countAvailable">{{
          tr('Reporting plants only', 'Veri alınan tesislerde')
        }}</small>
        <ChevronRight :size="15" />
      </button>
      <p v-if="actionError || logError || liveError" class="notice error" role="alert">
        {{ t(actionError || logError || liveError) }}
      </p>
      <p v-if="message" class="notice" role="status">{{ message }}</p>
      <p v-for="s in failures" :key="s.site.id" class="notice error" role="alert">
        {{ s.site.name }} · {{ t(s.error) }}
        <button type="button" @click="listing.refresh">{{ tr('Retry', 'Yeniden dene') }}</button>
      </p>
      <div class="ev-workspace" :class="{ compact: !sidebar }">
        <EventsCategories
          :sidebar="sidebar"
          :cat-open="catOpen"
          :category="category"
          :counts="counts"
          @toggle-section="toggleSection"
          @toggle-sidebar="toggleSidebar"
          @select="setCategory"
        />
        <EventsList
          v-model:limit="limit"
          :category="category"
          :total="total"
          :group="group"
          :visible="visible"
          :grouped="grouped"
          :row-count="rows.length"
          :latest-key="latestKey"
          :highlight-key="highlightKey"
          :has-rule-filter="Boolean(ruleFilter)"
          :pending="pending"
          :loading="listing.loading.value"
          :failure-count="failures.length"
          :page="page"
          :page-total="pageTotal"
          :has-next="hasNext"
          :displayed="displayed"
          :actionable="actionable"
          :aria-busy="listing.loading.value"
          @act="act"
          @open="(row, mode) => (dialog = { row, mode })"
          @previous="previous"
          @next="next"
          @log="log"
        />
      </div>
    </template>
    <Reports v-else-if="tab === 'reports'" :sites="targets" :filters="filters" />
    <ReportViews v-else :tab="tab" :sites="targets" :query="query" :valid="valid" />
    <EventDialog
      v-if="dialog"
      :key="rowKey(dialog.row) + dialog.mode"
      :row="dialog.row"
      :mode="dialog.mode"
      @close="dialog = undefined"
      @updated="listing.refresh"
    />
    </template>
  </div>
</template>
