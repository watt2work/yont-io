<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowDownToLine, ListTree, ScrollText } from 'lucide-vue-next'
import { request, describeError, sitePath, API_BASE, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import {
  activityName,
  base,
  columns,
  format,
  label,
  tr,
  type Column,
  type WindowFilter,
  type Site,
} from './model'
const props = defineProps<{
  tab: 'summary' | 'export' | 'log'
  sites: Site[]
  query: (id: string) => WindowFilter
  valid: boolean
}>()
const row = ref<Column>('event'),
  col = ref<Column | ''>('severity')
const downloading = ref(false),
  error = ref(''),
  done = ref('')
const args = computed(() =>
  props.valid ? props.sites.map((site) => ({ site, q: props.query(site.id) })) : [],
)
type Group = { row: string | null; col: string | null; count: number }
const pivot = useLoad((signal) => {
  const r = row.value,
    c = col.value
  if (props.tab !== 'summary') return Promise.resolve([])
  return Promise.all(
    args.value.map(
      async ({ site, q }) =>
        (
          await request<{ groups: Group[] }>(
            base + '/summary',
            'POST',
            { ...q, row: r, column: c || null },
            signal,
            site.id,
          )
        ).groups,
    ),
  )
})
const matrix = computed(() => {
  const rows = new Map<string, Map<string, number>>(),
    columns = new Map<string, number>()
  let total = 0
  for (const g of pivot.data.value?.flat() || []) {
    const r = g.row ?? '',
      c = g.col ?? '',
      values = rows.get(r) || new Map<string, number>()
    values.set(c, (values.get(c) || 0) + g.count)
    rows.set(r, values)
    columns.set(c, (columns.get(c) || 0) + g.count)
    total += g.count
  }
  return {
    rows: [...rows].sort(([a], [b]) => a.localeCompare(b)),
    cols: [...columns.keys()].sort(),
    totals: columns,
    total,
  }
})
const rowPage = ref(0),
  colPage = ref(0)
watch([args, row, col], () => {
  rowPage.value = 0
  colPage.value = 0
})
const visibleCols = computed(() => matrix.value.cols.slice(colPage.value * 12, (colPage.value + 1) * 12))
async function download() {
  if (downloading.value || !args.value.length) return
  const sites = args.value
  downloading.value = true
  error.value = ''
  done.value = ''
  try {
    const files = await Promise.all(
      sites.map(async ({ site, q }) => {
        const res = await fetch(sitePath(API_BASE + base + '/export', site.id), {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(q),
        })
        if (!res.ok) throw Error(site.name + ' · HTTP ' + res.status)
        return {
          name: 'events-' + encodeURIComponent(site.id) + '-' + q.start.slice(0, 10) + '.csv',
          bytes: new Uint8Array(await res.arrayBuffer()),
        }
      }),
    )
    let out: Blob, name: string
    if (files.length === 1) {
      out = new Blob([files[0].bytes], { type: 'text/csv;charset=utf-8' })
      name = files[0].name
    } else {
      const { zipSync } = await import('fflate')
      out = new Blob([new Uint8Array(zipSync(Object.fromEntries(files.map((f) => [f.name, f.bytes]))))], {
        type: 'application/zip',
      })
      name = 'yont-io-events.zip'
    }
    const a = document.createElement('a'),
      url = URL.createObjectURL(out)
    a.href = url
    a.download = name
    a.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    done.value = tr('Export downloaded.', 'Dışa aktarım indirildi.')
  } catch (e) {
    error.value = e instanceof Error ? e.message : describeError(e)
  } finally {
    downloading.value = false
  }
}
type Entry = {
  id: string
  site_id: string
  equipment_id: string | null
  alarm_id: string | null
  actor: string
  action: string
  detail: string
  changed_at: string
}
type LogPage = { site: Site; items: Entry[]; more: boolean }
const log = useLoad((signal) =>
  props.tab === 'log'
    ? Promise.all(
        args.value.map(async ({ site, q }): Promise<LogPage> => {
          const params = new URLSearchParams({ start: q.start, end: q.end, equipment: q.equipment })
          return {
            site,
            ...(await request<{ items: Entry[]; more: boolean }>(
              base + '/log?' + params,
              'GET',
              undefined,
              signal,
              site.id,
            )),
          }
        }),
      )
    : Promise.resolve([]),
)
const extra = ref<LogPage[]>([]),
  logBusy = ref(false)
let generation = 0
watch(
  [args, () => props.tab],
  () => {
    generation++
    extra.value = []
    error.value = ''
    done.value = ''
    logBusy.value = false
  },
  { flush: 'sync' },
)
const pages = computed(() => [...(log.data.value || []), ...extra.value])
const pendingSites = computed(() =>
  args.value.filter(({ site }) => pages.value.filter((p) => p.site.id === site.id).at(-1)?.more),
)
const entries = computed(() =>
  [...new Map(pages.value.flatMap((p) => p.items.map((e) => [e.site_id + e.id, e] as const))).values()].sort(
    (a, b) => b.changed_at.localeCompare(a.changed_at) || b.id.localeCompare(a.id),
  ),
)
async function moreLog() {
  if (logBusy.value) return
  const current = generation
  logBusy.value = true
  error.value = ''
  try {
    const result = await Promise.all(
      pendingSites.value.map(async ({ site, q }) => {
        const params = new URLSearchParams({
          start: q.start,
          end: q.end,
          equipment: q.equipment,
          offset: String(
            pages.value.filter((p) => p.site.id === site.id).reduce((n, p) => n + p.items.length, 0),
          ),
        })
        return {
          site,
          ...(await request<{ items: Entry[]; more: boolean }>(
            base + '/log?' + params,
            'GET',
            undefined,
            undefined,
            site.id,
          )),
        }
      }),
    )
    if (generation === current) extra.value.push(...result)
  } catch (e) {
    if (generation === current) error.value = describeError(e)
  } finally {
    if (generation === current) logBusy.value = false
  }
}
</script>
<template>
  <section class="panel ev-secondary">
    <template v-if="tab === 'summary'"
      ><h2><ListTree :size="18" />{{ tr('Summary table', 'Özet tablo') }}</h2>
      <div class="ev-actions">
        <label
          >{{ tr('Rows', 'Satırlar')
          }}<select v-model="row">
            <option v-for="key in columns" :key="key" :value="key">{{ label(key) }}</option>
          </select></label
        ><label
          >{{ tr('Columns', 'Kolonlar')
          }}<select v-model="col">
            <option value="">{{ tr('Count only', 'Yalnız sayı') }}</option>
            <option v-for="key in columns" :key="key" :value="key">{{ label(key) }}</option>
          </select></label
        >
      </div>
      <p v-if="pivot.error.value" class="notice error" role="alert">{{ t(pivot.error.value) }}</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{{ label(row) }}</th>
              <th v-for="c in col ? visibleCols : []" :key="c">{{ format(col as Column, c) }}</th>
              <th>{{ tr('Total', 'Toplam') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="[k, cells] in matrix.rows.slice(rowPage * 50, (rowPage + 1) * 50)" :key="k">
              <th>{{ format(row, k) }}</th>
              <td v-for="c in col ? visibleCols : []" :key="c">{{ cells.get(c) || 0 }}</td>
              <td>{{ [...cells.values()].reduce((a, b) => a + b, 0) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <th>{{ tr('Total', 'Toplam') }}</th>
              <td v-for="c in col ? visibleCols : []" :key="c">{{ matrix.totals.get(c) }}</td>
              <td>{{ matrix.total }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p v-if="pivot.loading.value">{{ tr('Loading…', 'Yükleniyor…') }}</p>
      <div class="ev-actions">
        <template v-if="matrix.rows.length > 50"
          ><button type="button" :disabled="!rowPage" @click="rowPage--">‹ {{ tr('Rows', 'Satırlar') }}</button
          ><button type="button" :disabled="(rowPage + 1) * 50 >= matrix.rows.length" @click="rowPage++">
            {{ tr('Rows', 'Satırlar') }} ›
          </button></template
        ><template v-if="col && matrix.cols.length > 12"
          ><button type="button" :disabled="!colPage" @click="colPage--">‹ {{ tr('Columns', 'Kolonlar') }}</button
          ><button type="button" :disabled="(colPage + 1) * 12 >= matrix.cols.length" @click="colPage++">
            {{ tr('Columns', 'Kolonlar') }} ›
          </button></template
        >
      </div>
    </template>
    <template v-else-if="tab === 'export'"
      ><h2><ArrowDownToLine :size="18" />{{ tr('Export events', 'Olayları dışa aktar') }}</h2>
      <p>
        {{
          tr(
            'Download all occurrences matching the selected dates and filters. Multiple plants are packaged as one ZIP file with a CSV per plant.',
            'Seçili tarihlere ve filtrelere uyan tüm açılışları indirin. Birden fazla tesis seçildiğinde her tesisin CSV dosyası tek ZIP içinde sunulur.',
          )
        }}
      </p>
      <button type="button" class="primary" :disabled="!valid || !sites.length || downloading" @click="download">
        <ArrowDownToLine :size="15" />{{
          downloading
            ? tr('Preparing…', 'Hazırlanıyor…')
            : sites.length > 1
              ? tr('Download ZIP', 'ZIP indir')
              : tr('Download CSV', 'CSV indir')
        }}
      </button>
      <p v-if="done" role="status">{{ done }}</p></template
    >
    <template v-else
      ><h2><ScrollText :size="18" />{{ tr('Watch log', 'İzleme günlüğü') }}</h2>
      <p v-if="log.error.value" class="notice error" role="alert">{{ t(log.error.value) }}</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{{ tr('Time', 'Zaman') }} UTC</th>
              <th>{{ tr('Action', 'Hareket') }}</th>
              <th>{{ tr('Actor', 'Kullanıcı') }}</th>
              <th>{{ tr('Plant / Unit', 'Tesis / Ünite') }}</th>
              <th>Alarm</th>
              <th>{{ tr('Details', 'Ayrıntı') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in entries" :key="e.site_id + e.id">
              <td>{{ utc(e.changed_at) }}</td>
              <td>{{ activityName(e.action) }}</td>
              <td>{{ e.actor }}</td>
              <td>{{ e.site_id }} {{ e.equipment_id }}</td>
              <td>
                <code>{{ e.alarm_id || '—' }}</code>
              </td>
              <td class="ev-detail-cell">{{ e.detail || '—' }}</td>
            </tr>
            <tr v-if="!entries.length">
              <td colspan="6" class="empty">
                {{
                  log.loading.value
                    ? tr('Loading…', 'Yükleniyor…')
                    : tr('No activity in this period.', 'Bu aralıkta hareket yok.')
                }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <button type="button" v-if="pendingSites.length" :disabled="logBusy" @click="moreLog">
        {{ tr('Load more', 'Daha fazla getir') }}
      </button></template
    >
    <p v-if="error" class="notice error" role="alert">{{ t(error) }}</p>
  </section>
</template>
