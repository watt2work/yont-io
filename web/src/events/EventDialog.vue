<script setup lang="ts">
import C01Review from './C01Review.vue'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Activity, ArrowUpRight, ChevronDown, ChevronRight, X } from 'lucide-vue-next'
import { describeError, request, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { rowKey as explorerKey } from '../explorer/model'
import { base, duration, format, tr, type AlarmTag, type Row } from './model'
const props = defineProps<{ row: Row; mode: 'analysis' | 'history' | 'comment' }>()
const emit = defineEmits<{ close: []; updated: [] }>()
const router = useRouter(),
  modal = ref<HTMLDialogElement>(),
  selected = ref<string[]>([]),
  note = ref(''),
  busy = ref(false),
  error = ref(''),
  pending = ref('')
const path = base + '/' + props.row.alarm_id,
  site = props.row.site_id
type Analysis = { tags: AlarmTag[]; previous: { count: number; last: string | null }; event: Row }
type Bucket = { count: number; duration: number }
type HistoryData = { as_of: string; first: string; last: string; periods: Record<string, Bucket> }
type Interval = { alarm_id: string; opened_at: string; closed_at: string | null; duration: number }
const analysis = useLoad(async (signal) => {
  if (props.mode !== 'analysis') return
  const data = await request<Analysis>(path + '/analysis', 'GET', undefined, signal, site)
  if (!signal.aborted) selected.value = data.tags.slice(0, 4).map((t) => t.id)
  return data
})
const history = useLoad((signal) =>
  props.mode === 'history'
    ? request<HistoryData>(path + '/history', 'GET', undefined, signal, site)
    : Promise.resolve(undefined),
)
const groups = [
  ['all', 'All time', 'Tüm zamanlar'],
  ['24h', 'Last 24 hours', 'Son 24 saat'],
  ['7d', 'Last 7 days', 'Son 7 gün'],
  ['30d', 'Last 30 days', 'Son 30 gün'],
  ['open', 'Currently open', 'Şu anda açık'],
] as const
const period = ref(''),
  list = ref<Interval[]>([]),
  more = ref(false),
  loading = ref(false),
  intervalError = ref('')
let controller: AbortController | undefined
const lifetime = new AbortController()
onMounted(() => modal.value?.showModal())
onBeforeUnmount(() => {
  controller?.abort()
  lifetime.abort()
})
function expand(id: string) {
  controller?.abort()
  period.value = period.value === id ? '' : id
  list.value = []
  more.value = false
  intervalError.value = ''
  if (period.value) void loadIntervals()
}
async function loadIntervals() {
  if (!history.data.value) return
  const abort = new AbortController()
  controller = abort
  loading.value = true
  intervalError.value = ''
  try {
    const query = new URLSearchParams({
      period: period.value,
      as_of: history.data.value.as_of,
      offset: String(list.value.length),
    })
    const r = await request<{ items: Interval[]; more: boolean }>(
      path + '/intervals?' + query,
      'GET',
      undefined,
      abort.signal,
      site,
    )
    if (!abort.signal.aborted) {
      list.value.push(...r.items)
      more.value = r.more
    }
  } catch (e) {
    if (!abort.signal.aborted) intervalError.value = describeError(e)
  } finally {
    if (!abort.signal.aborted) loading.value = false
  }
}
const picked = computed(
  () => analysis.data.value?.tags.filter((tag) => selected.value.includes(tag.id)) || [],
)
async function openTarget(name: 'trend' | 'explorer' | 'dataport') {
  if (!picked.value.length || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const tags = picked.value
    await request(
      base + '/activity',
      'POST',
      {
        action: 'open_' + name,
        alarm_id: props.row.alarm_id,
        detail: tags
          .map((t) => t.name + ' / ' + t.source)
          .join(', ')
          .slice(0, 2000),
      },
      lifetime.signal,
      site,
    )
    const start = new Date(Date.parse(props.row.opened_at) - 300000).toISOString()
    const end = new Date(
      (props.row.closed_at
        ? Date.parse(props.row.closed_at)
        : Math.max(Date.now(), Date.parse(props.row.opened_at))) + 300000,
    ).toISOString()
    const query =
      name === 'explorer'
        ? {
            site,
            unit: props.row.equipment_id,
            tab: 'mapping',
            pick: tags.map((tag) => explorerKey(site, tag.id)),
          }
        : {
            site,
            equipment: props.row.equipment_id,
            start,
            end,
            ...(name === 'trend'
              ? { signal: tags[0].name, series: tags.map((tag) => JSON.stringify([tag.name, tag.source])) }
              : { tags: tags.map((tag) => tag.id) }),
          }
    await router.push({ name, query })
  } catch (e) {
    if (!lifetime.signal.aborted) error.value = describeError(e)
  } finally {
    busy.value = false
  }
}
let pendingNote = '',
  actionId = ''
async function comment() {
  const value = note.value.trim()
  if (!value || busy.value) return
  if (pendingNote !== value) {
    pendingNote = value
    actionId = crypto.randomUUID()
  }
  busy.value = true
  error.value = ''
  pending.value = ''
  try {
    const r = await request<{ status: string }>(
      '/events/' + props.row.alarm_id + '/actions',
      'POST',
      { site_id: site, action: 'comment', action_id: actionId, details: { note: value } },
      lifetime.signal,
      site,
    )
    if (r.status === 'confirmed') {
      emit('updated')
      emit('close')
    } else
      pending.value = tr(
        'Awaiting journal confirmation. Retry this comment.',
        'Kalıcı onay bekleniyor. Aynı yorumu tekrar gönderebilirsiniz.',
      )
  } catch (e) {
    if (!lifetime.signal.aborted) error.value = describeError(e)
  } finally {
    busy.value = false
  }
}
function toggleTag(id: string) {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((x) => x !== id)
    : selected.value.length < 64
      ? [...selected.value, id]
      : selected.value
}
</script>
<template>
  <dialog
    ref="modal"
    class="ev-dialog"
    aria-labelledby="ev-dialog-title"
    @cancel.prevent="emit('close')"
    @click="$event.target === modal && emit('close')"
  >
    <section class="ev-dialog-body">
      <header>
        <div>
          <small>{{
            mode === 'analysis'
              ? tr('Event analysis', 'Alarm analizi')
              : mode === 'history'
                ? tr('Alarm history', 'Alarm geçmişi')
                : tr('Annotation-Reason', 'Açıklama-Gerekçe')
          }}</small>
          <h2 id="ev-dialog-title">{{ format('event', row.event) }}</h2>
          <p>{{ row.plant }} · {{ row.unit }} · {{ utc(row.opened_at) }} UTC</p>
        </div>
        <button type="button" class="ev-icon" :aria-label="tr('Close', 'Kapat')" @click="emit('close')">
          <X :size="18" />
        </button>
      </header>
      <p v-if="analysis.error.value || history.error.value || error" role="alert" class="notice error">
        {{ t(analysis.error.value || history.error.value || error) }}
      </p>
      <p
        v-if="
          (mode === 'analysis' && analysis.loading.value) || (mode === 'history' && history.loading.value)
        "
        role="status"
      >
        {{ tr('Loading…', 'Yükleniyor…') }}
      </p>
      <template v-if="mode === 'analysis' && analysis.data.value">
        <C01Review :key="row.site_id + row.alarm_id" :row="row" />
        <div class="ev-insight">
          <Activity :size="19" />
          <div>
            <strong
              >{{ analysis.data.value.previous.count }}
              {{ tr('previous occurrences', 'önceki açılış') }}</strong
            >
            <p v-if="analysis.data.value.previous.last">
              {{ tr('Previous start', 'Önceki başlangıç') }} ·
              {{ utc(analysis.data.value.previous.last) }} UTC
            </p>
          </div>
        </div>
        <h3>
          {{ tr('Related tags', 'İlgili tagler') }}
          <small
            >{{ selected.length }} / {{ analysis.data.value.tags.length }}
            {{ tr('selected', 'seçili') }}</small
          >
        </h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{{ tr('Select', 'Seç') }}</th>
                <th>Tag</th>
                <th>{{ tr('Source', 'Kaynak') }}</th>
                <th>{{ tr('Unit', 'Birim') }}</th>
                <th>{{ tr('Description', 'Açıklama') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="tag in analysis.data.value.tags" :key="tag.id">
                <td>
                  <input
                    type="checkbox"
                    :aria-label="tag.name + ' / ' + tag.source"
                    :checked="selected.includes(tag.id)"
                    :disabled="selected.length >= 64 && !selected.includes(tag.id)"
                    @change="toggleTag(tag.id)"
                  />
                </td>
                <td>{{ tag.name }}</td>
                <td>{{ tag.source }}</td>
                <td>{{ tag.unit || '—' }}</td>
                <td>{{ tag.descriptor || '—' }}</td>
              </tr>
              <tr v-if="!analysis.data.value.tags.length">
                <td colspan="5" class="empty">
                  {{
                    tr(
                      'No linked tags in the facility catalogue.',
                      'Tesis kataloğunda ilişkili tag kaydı yok.',
                    )
                  }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="ev-actions">
          <button type="button"
            v-for="name in ['trend', 'dataport', 'explorer'] as const"
            :key="name"
            :disabled="!selected.length || busy"
            @click="openTarget(name)"
          >
            {{ { trend: 'Trend', dataport: 'Dataport', explorer: 'Explorer' }[name] }}
            <ArrowUpRight :size="14" />
          </button>
        </div>
      </template>
      <template v-if="mode === 'history' && history.data.value">
        <div class="ev-history-dates">
          <div>
            <small>{{ tr('First occurrence', 'İlk açılış') }}</small
            ><strong>{{ utc(history.data.value.first) }} UTC</strong>
          </div>
          <div>
            <small>{{ tr('Last occurrence', 'Son açılış') }}</small
            ><strong>{{ utc(history.data.value.last) }} UTC</strong>
          </div>
        </div>
        <p class="ev-hint">
          {{
            tr(
              'Periods count starts. Durations run to the end of each occurrence or to the displayed observation time.',
              'Dönemler açılış zamanına göre sayılır. Süreler kapanışa veya gösterilen gözlem zamanına kadardır.',
            )
          }}
          {{ utc(history.data.value.as_of) }} UTC
        </p>
        <section v-for="[id, en, translation] in groups" :key="id" class="ev-history-group">
          <button type="button" :aria-expanded="period === id" @click="expand(id)">
            <component :is="period === id ? ChevronDown : ChevronRight" :size="15" /><strong>{{
              tr(en, translation)
            }}</strong
            ><span>{{ history.data.value.periods[id].count }} {{ tr('occurrences', 'açılış') }}</span
            ><span>Σ {{ duration(history.data.value.periods[id].duration) }}</span>
          </button>
          <div v-if="period === id" class="ev-history-items">
            <div v-if="list.length" class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{{ tr('Start', 'Başlangıç') }} UTC</th>
                    <th>{{ tr('End', 'Bitiş') }} UTC</th>
                    <th>{{ tr('Duration', 'Süre') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="i in list" :key="i.alarm_id">
                    <td>{{ utc(i.opened_at) }}</td>
                    <td>{{ i.closed_at ? utc(i.closed_at) : tr('Open', 'Açık') }}</td>
                    <td>{{ duration(i.duration) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="loading">{{ tr('Loading…', 'Yükleniyor…') }}</p>
            <p v-else-if="intervalError" role="alert">{{ t(intervalError) }}</p>
            <p v-else-if="!list.length">
              {{ tr('No occurrences in this period.', 'Bu dönemde açılış yok.') }}
            </p>
            <button type="button" v-if="more || intervalError" :disabled="loading" @click="loadIntervals">
              {{ tr('Load intervals', 'Aralıkları getir') }}
            </button>
          </div>
        </section>
      </template>
      <form v-if="mode === 'comment'" @submit.prevent="comment">
        <label
          >{{ tr('Annotation-Reason', 'Açıklama-Gerekçe')
          }}<textarea v-model="note" required maxlength="2000" rows="3" /></label
        ><button type="submit" class="primary" :disabled="busy || !note.trim()">
          {{ tr('Save comment', 'Yorumu kaydet') }}
        </button>
        <p v-if="pending" role="status">{{ pending }}</p>
      </form>
    </section>
  </dialog>
</template>
