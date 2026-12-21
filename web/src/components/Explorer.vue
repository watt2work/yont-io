<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch, watchEffect } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import {
  Activity,
  AlarmClock,
  ArrowUpRight,
  BellRing,
  BookOpen,
  ChartNoAxesCombined,
  Check,
  ClipboardList,
  Database,
  FileClock,
  GitFork,
  LayoutDashboard,
  Link2,
  ListFilter,
  Plus,
  RefreshCw,
  Tags,
  Upload,
  X,
} from 'lucide-vue-next'
import { describeError, identity, request } from '../api'
import { useLoad } from '../context'
import { technologyName } from '../fleetMap'
import { t } from '../i18n'
import {
  inventory,
  liveTable,
  overviewColumns,
  type OverviewCaptions,
  queryList,
  useCatalogs,
  type Row,
  type Site,
  type Tab,
  type TableKind,
} from '../explorer/model'
import Overview from '../explorer/Overview.vue'
import Grid from '../explorer/Grid.vue'
import Modal from '../explorer/Modal.vue'
import ExcelImport from '../explorer/Import.vue'
import AlarmForm from '../explorer/AlarmForm.vue'
import Requests from '../explorer/Requests.vue'
import History from '../explorer/History.vue'
import Dictionary from '../explorer/Dictionary.vue'
import '../explorer/explorer.css'

const props = defineProps<{ sites: Site[]; incomplete?: boolean }>()
const route = useRoute(),
  router = useRouter()
const tabs = [
  { id: 'overview', name: 'Genel bakış', icon: LayoutDashboard },
  { id: 'tags', name: 'Tagler', icon: Tags },
  { id: 'mapping', name: 'Tag eşlemesi', icon: GitFork },
  { id: 'alarms', name: 'Alarmlar', icon: BellRing },
  { id: 'changelog', name: 'Değişiklik günlüğü', icon: FileClock },
  { id: 'health', name: 'Veri sağlığı', icon: Activity },
  { id: 'requests', name: 'Alarm talepleri', icon: ClipboardList },
  { id: 'dictionary', name: 'Ekipman sözlüğü', icon: BookOpen },
]
const tab = computed<Tab>(() =>
  tabs.some((s) => s.id === route.query.tab) ? (route.query.tab as Tab) : 'overview',
)
const connectionKey = 'yont-io.explorer.connections.' + identity.value?.subject
function readConnections(): string[] | null {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(connectionKey) || 'null')
    return Array.isArray(ids) && ids.every((id) => typeof id === 'string') ? ids : null
  } catch {
    return null
  }
}
const connections = ref(readConnections())
const connected = computed(() =>
  props.sites.filter((s) => connections.value === null || connections.value.includes(s.id)),
)
const available = computed(() => {
  if (queryList(route.query.db).length) return props.sites
  if (route.query.site) return props.sites.filter((s) => s.id === route.query.site)
  return connected.value
})
const options = computed(() =>
  props.sites.filter((s) => connected.value.some((c) => c.id === s.id) || siteIds.value.includes(s.id)),
)
const checking = ref(false),
  connectionError = ref('')

const { siteIds, data } = useCatalogs(() => available.value)
const catalogs = computed(
  () => data.data.value?.flatMap((item) => (item.catalog ? [item.catalog] : [])) || [],
)
const failures = computed(() => data.data.value?.filter((item) => item.error) || [])
const partialScope = computed(() => {
  if (failures.value.length) return true
  if (!props.incomplete) return false
  const requested = queryList(route.query.db)
  const expected = requested.length ? requested : connections.value
  return expected === null || expected.some((id) => id !== '~' && !siteIds.value.includes(id))
})
const dataset = computed(() => inventory(catalogs.value))
const preferences = useLoad((signal) =>
  request<{ columns: string[]; captions?: OverviewCaptions }>(
    '/session/explorer-columns',
    'GET',
    undefined,
    signal,
  ),
)
const dialog = ref<'' | 'connections' | 'import' | 'alarm' | 'trend' | 'dataport'>(''),
  draft = ref<string[]>([])
const selected = ref<string[]>([]),
  tagState = ref('active'),
  tableCount = ref(0),
  notice = ref('')
const tagWriters = computed(() =>
  catalogs.value.filter((c) => c.roles.some((role) => ['author', 'editor', 'admin'].includes(role))),
)
const editors = computed(() => catalogs.value.filter((c) => c.roles.includes('editor')))
const scopeKey = computed(() =>
  JSON.stringify([
    siteIds.value,
    route.query.tech,
    route.query.plant,
    route.query.unit,
    route.query.pick,
    route.query.ids,
    tab.value,
  ]),
)
watch(
  scopeKey,
  () => {
    selected.value = []
    tableCount.value = 0
    tagState.value = 'active'
    dialog.value = ''
    notice.value = ''
  },
  { flush: 'sync' },
)
const filteredScope = computed(() => ({
  tech: String(route.query.tech || ''),
  plant: String(route.query.plant || ''),
  unit: String(route.query.unit || ''),
}))
const picks = computed(() => queryList(route.query.pick)),
  ruleIds = computed(() => queryList(route.query.ids))
const dayStart = computed(
  () => new Map(catalogs.value.map((c) => [c.site_id, Date.parse(c.counts.day_start)])),
)
function scoped(r: Row) {
  const f = filteredScope.value
  return (
    (!f.tech || r.technology === f.tech) &&
    (!f.plant || r.site_id === f.plant) &&
    (!f.unit || r.equipment_id === f.unit)
  )
}
const tableRows = computed(() => {
  const { tags, alarms } = dataset.value
  if (tab.value === 'health') return [...tags, ...alarms].filter((r) => r.active && scoped(r))
  if (tab.value === 'alarms')
    return alarms.filter(
      (r) => r.active && scoped(r) && (!ruleIds.value.length || ruleIds.value.includes(r.key)),
    )
  return tags.filter((r) => {
    if (!scoped(r)) return false
    if (tab.value === 'mapping') return picks.value.length ? picks.value.includes(r.key) : r.active
    if (tagState.value === 'removed') return !r.active
    if (tagState.value === 'added')
      return (
        r.active &&
        r.last_change === 'added' &&
        Date.parse(String(r.changed_at)) >= (dayStart.value.get(r.site_id) ?? Infinity)
      )
    return tagState.value === 'all' || r.active
  })
})
const picked = computed(() =>
  selected.value.map((k) => tableRows.value.find((r) => r.key === k)).filter((r): r is Row => !!r),
)
watch(tableRows, (rows) => {
  const current = new Set(rows.map((r) => r.key))
  selected.value = selected.value.filter((k) => current.has(k))
})
const tableMode = computed(() =>
  ['tags', 'mapping', 'alarms', 'health'].includes(tab.value) ? (tab.value as TableKind) : null,
)
const title = computed(() => t(tabs.find((item) => item.id === tab.value)!.name))
const chips = computed(() => {
  const f = filteredScope.value,
    site = catalogs.value.find((c) => c.site_id === f.plant)
  return [
    f.tech ? technologyName(f.tech) : '',
    site?.plant,
    f.unit ? site?.assets.find((a) => a.id === f.unit)?.name || f.unit : '',
    picks.value.length ? t('{n} tag seçimi', { n: picks.value.length }) : '',
    ruleIds.value.length ? t('Alarm seçimi') : '',
  ].filter(Boolean)
})
function switchTab(next: string, extra: LocationQueryRaw = {}) {
  const query: LocationQueryRaw = {
    ...(route.query.site ? { site: route.query.site } : {}),
    ...(route.query.db ? { db: route.query.db } : {}),
    ...extra,
  }
  if (next !== 'overview') query.tab = next
  void router.push({ name: 'explorer', query })
}
function manageConnections() {
  draft.value = connected.value.map((site) => site.id)
  connectionError.value = ''
  dialog.value = 'connections'
}
async function saveConnections() {
  checking.value = true
  connectionError.value = ''
  try {
    const ids = props.sites.map((s) => s.id).filter((id) => draft.value.includes(id))
    await Promise.all(ids.map((id) => request('/explorer/counts', 'GET', undefined, undefined, id)))
    const saved = ids.length === props.sites.length ? null : ids
    try {
      localStorage.setItem(connectionKey, JSON.stringify(saved))
    } catch {
      /* Keep session preferences. */
    }
    connections.value = saved
    selectDatabases(ids)
  } catch (cause) {
    connectionError.value = t(describeError(cause))
  } finally {
    checking.value = false
  }
}
function selectDatabases(ids: string[]) {
  const db =
    ids.length &&
    ids.length === connected.value.length &&
    ids.every((id) => connected.value.some((s) => s.id === id))
      ? undefined
      : ids.length
        ? ids
        : '~'
  dialog.value = ''
  void router.push({ name: 'explorer', query: { tab: tab.value === 'overview' ? undefined : tab.value, db } })
}
function openModule(name: 'trend' | 'dataport', r?: Row) {
  if (!r && picked.value.length === 1) r = picked.value[0]
  if (!r) {
    dialog.value = name
    return
  }
  void router.push({
    name,
    query: {
      site: r.site_id,
      equipment: r.equipment_id,
      signal: r.name,
      source: r.source,
      tag: r.id,
    },
  })
}
function openEvents() {
  const sites = [...new Set(picked.value.map((r) => r.site_id))]
  void router.push({
    name: 'events',
    query: { rule: picked.value.map((r) => r.key), site: sites.length === 1 ? sites[0] : undefined },
  })
}
function done(msg: string) {
  dialog.value = ''
  notice.value = msg
}
const connectionStatus = computed(() => {
  if (!siteIds.value.length) return partialScope.value ? 'offline' : 'unselected'
  if (!data.data.value) return 'checking'
  if (partialScope.value) return catalogs.value.length ? 'partial' : 'offline'
  return 'online'
})
watchEffect(() => {
  liveTable.value = {
    databases: catalogs.value.map((c) => c.database),
    subject: identity.value?.subject || '',
    label: title.value,
    rows: tableCount.value,
    total: tableMode.value ? tableRows.value.length : tableCount.value,
    counts: catalogs.value.map((c) => c.counts),
    status: connectionStatus.value,
  }
})
onBeforeUnmount(() => {
  liveTable.value = undefined
})
</script>
<template>
  <div class="explorer">
    <nav class="exp-tabs" :aria-label="t('Explorer sekmeleri')">
      <button
        v-for="item in tabs"
        :key="item.id"
        type="button"
        :aria-current="tab === item.id ? 'page' : undefined"
        @click="switchTab(item.id)"
      >
        <component :is="item.icon" :size="16" />{{ t(item.name) }}
      </button>
    </nav>
    <div class="exp-scope">
      <div>
        <Database :size="17" /><label
          >{{ t('Veritabanı') }}
          <select
            :value="siteIds.length === 1 ? siteIds[0] : siteIds.length === 0 ? 'none' : 'all'"
            @change="
              selectDatabases(
                ($event.target as HTMLSelectElement).value === 'all'
                  ? connected.map((s) => s.id)
                  : [($event.target as HTMLSelectElement).value],
              )
            "
          >
            <option v-if="!siteIds.length" value="none" disabled>{{ t('Bağlantı seçin') }}</option>
            <option value="all">
              {{
                siteIds.length > 1 && siteIds.length < sites.length
                  ? t('{n} bağlı veritabanı', { n: siteIds.length })
                  : t('Tüm veritabanları')
              }}
            </option>
            <option v-for="s in options" :key="s.id" :value="s.id">
              {{ s.name
              }}{{
                catalogs.find((c) => c.site_id === s.id)
                  ? ' · ' + catalogs.find((c) => c.site_id === s.id)?.database
                  : ''
              }}
            </option>
          </select></label
        ><button type="button" class="exp-text-button" @click="manageConnections">
          <Link2 :size="15" />{{ t('Bağlantıları yönet') }}
        </button>
      </div>
      <button type="button" class="exp-text-button" :disabled="data.loading.value" @click="data.refresh()">
        <RefreshCw :size="14" />{{ t('Yenile') }}
      </button>
    </div>
    <p v-for="failure in failures" :key="failure.site" role="alert" class="notice error">
      {{ sites.find((s) => s.id === failure.site)?.name }} · {{ t(failure.error) }}
    </p>
    <p v-if="preferences.error.value" role="alert" class="notice error">{{ t(preferences.error.value) }}</p>
    <p v-if="notice" role="status" class="notice">{{ notice }}</p>
    <div v-if="chips.length" class="exp-chips">
      <ListFilter :size="15" /><span v-for="chip in chips" :key="String(chip)">{{ chip }}</span
      ><button type="button" @click="switchTab(tab)"><X :size="13" />{{ t('Filtreyi kaldır') }}</button>
    </div>
    <p v-if="!siteIds.length" class="notice">
      {{ t('Kataloğu görüntülemek için bir veritabanı bağlayın.') }}
    </p>
    <p v-else-if="data.loading.value && !data.data.value" role="status" class="notice">
      {{ t('Envanter okunuyor…') }}
    </p>
    <template v-else-if="catalogs.length">
      <Overview
        v-if="tab === 'overview'"
        :units="dataset.units"
        :partial="partialScope"
        :columns="preferences.data.value?.columns || overviewColumns"
        :captions="preferences.data.value?.captions"
        @drill="switchTab"
        @count="tableCount = $event"
      />
      <Grid
        v-else-if="tableMode"
        :key="scopeKey"
        :kind="tableMode"
        :title="title"
        :rows="tableRows"
        :selected="selected"
        @select="selected = $event"
        @count="tableCount = $event"
        @related="
          (r) =>
            switchTab('alarms', { ids: (r.alarm_ids as string[])?.length ? (r.alarm_ids as string[]) : '~' })
        "
      >
        <template #heading>
          <span v-if="tab === 'health'" class="exp-health-note">{{
            t(
              'Son beş dakikada ölçümü gelmeyen tagler gecikmiş görünür. Alarm sağlığı bağlı taglerin en düşük kalitesini gösterir.',
            )
          }}</span>
          <select v-if="tab === 'tags'" v-model="tagState" :aria-label="t('Tag yaşam döngüsü')">
            <option value="active">{{ t('Etkin tagler') }}</option>
            <option value="added">{{ t('Bugün eklenenler') }}</option>
            <option value="removed">{{ t('Kaldırılan tagler') }}</option>
            <option value="all">{{ t('Tüm kayıtlar') }}</option>
          </select>
          <button type="button" v-if="tab === 'alarms' && editors.length" class="primary" @click="dialog = 'alarm'">
            <Plus :size="15" />{{ t('Yeni alarm tanımı') }}
          </button>
        </template>
        <template #tools
          ><button type="button"
            v-if="(tab === 'tags' && tagWriters.length) || (tab === 'alarms' && editors.length)"
            @click="dialog = 'import'"
          >
            <Upload :size="15" />{{ t('İçe aktar') }}
          </button></template
        >
        <template #selection>
          <template v-if="tab === 'tags' || tab === 'mapping'">
            <button type="button" @click="openModule('dataport')"><Database :size="14" />Dataport</button
            ><button type="button" @click="openModule('trend')"><ChartNoAxesCombined :size="14" />Trend</button>
            <button type="button" v-if="tab === 'tags'" @click="switchTab('mapping', { pick: selected })">
              <GitFork :size="14" />{{ t('Tag eşlemesi') }}
            </button>
            <button type="button"
              v-else
              @click="
                switchTab('alarms', {
                  ids: picked.flatMap((r) => r.alarm_ids as string[]).length
                    ? [...new Set(picked.flatMap((r) => r.alarm_ids as string[]))]
                    : '~',
                })
              "
            >
              <BellRing :size="14" />{{ t('İlişkili alarmlar') }}
            </button>
          </template>
          <template v-if="tab === 'alarms'"
            ><button type="button" @click="openEvents"><AlarmClock :size="14" />{{ t('Events’te ara') }}</button
            ><button type="button" @click="switchTab('changelog', { ids: selected })">
              <FileClock :size="14" />{{ t('Değişiklik günlüğü') }}
            </button></template
          >
        </template>
      </Grid>
      <History
        v-else-if="tab === 'changelog'"
        :catalogs="catalogs"
        :records="ruleIds"
        @count="tableCount = $event"
      />
      <Requests v-else-if="tab === 'requests'" :catalogs="catalogs" @count="tableCount = $event" />
      <template v-else-if="tab === 'dictionary'"
        ><Dictionary v-if="route.query.site || !identity?.site_catalog" />
        <div v-else class="exp-panel exp-form">
          <h2>{{ t('Ekipman sözlüğü') }}</h2>
          <RouterLink
            v-for="c in catalogs"
            :key="c.site_id"
            :to="{ name: 'explorer', query: { site: c.site_id, tab: 'dictionary' } }"
            >{{ c.plant }} <ArrowUpRight :size="14"
          /></RouterLink></div
      ></template>
    </template>
    <Modal v-if="dialog === 'connections'" :title="t('Veritabanı bağlantıları')" @close="dialog = ''"
      ><div class="exp-form">
        <label v-for="s in sites" :key="s.id" class="exp-check"
          ><input v-model="draft" type="checkbox" :value="s.id" /><Database :size="15" />{{ s.name
          }}<small>{{ catalogs.find((c) => c.site_id === s.id)?.database }}</small></label
        >
        <p v-if="connectionError" role="alert" class="notice error">{{ connectionError }}</p>
        <footer>
          <button type="button" class="primary" :disabled="checking" @click="saveConnections">
            <Check :size="15" />{{ t('Bağlantıları uygula') }}
          </button>
        </footer>
      </div></Modal
    >
    <Modal
      v-if="dialog === 'trend' || dialog === 'dataport'"
      :title="dialog === 'trend' ? 'Trend' : 'Dataport'"
      @close="dialog = ''"
      ><div class="exp-form">
        <button type="button" v-for="r in picked" :key="r.key" @click="openModule(dialog, r)">
          {{ r.plant }} · {{ r.unit }} · {{ r.name }} · {{ r.source }} <ArrowUpRight :size="14" />
        </button></div
    ></Modal>
    <ExcelImport
      v-if="dialog === 'import'"
      :kind="tab === 'alarms' ? 'alarms' : 'tags'"
      :catalogs="tab === 'alarms' ? editors : tagWriters"
      @close="dialog = ''"
      @done="(n) => done(t('{n} kayıt işlendi.', { n }))"
    />
    <AlarmForm
      v-if="dialog === 'alarm'"
      :catalogs="editors"
      @close="dialog = ''"
      @done="done(t('Alarm tanımı kaydedildi.'))"
    />
  </div>
</template>
