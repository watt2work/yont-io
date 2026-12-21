<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Mic, MicOff, RefreshCw, Volume2, VolumeX } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import { number, request, requestFailure, type RequestFailure } from '../api'
import { validValue, statistics, type Result, type Tag, type SelectedTag } from '../dataport/model'
import ResultChart from '../dataport/ResultChart.vue'
import { language } from '../preferences'
import { answerQuestion } from './answer'
import { siteSpeech, useReportSpeech } from './speech'
import '../dataport/dataport.css'
import './reports.css'

type Site = { id: string; name: string }
type SpeechResult = { results: ArrayLike<ArrayLike<{ transcript: string }>> }
type Recognition = { lang: string; onresult: ((event: SpeechResult) => void) | null; onerror: (() => void) | null; onend: (() => void) | null; start: () => void; stop: () => void }
type SpeechWindow = Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition }
const props = defineProps<{ sites: Site[] }>()
const route = useRoute(), router = useRouter()
const text = (tr: string, en: string) => language.value === 'tr' ? tr : en
const site = computed(() => {
  const requested = route.query.site
  if (typeof requested === 'string' && requested) {
    return props.sites.some(item => item.id === requested) ? requested : ''
  }
  return props.sites[0]?.id || ''
})
const equipment = ref(''), chosen = ref<string[]>([]), hours = ref(24), interval = ref('5m')
const tags = ref<SelectedTag[]>([]), result = ref<Result>(), loadingTags = ref(false), loading = ref(false)
const error = ref<RequestFailure>(), tagError = ref<RequestFailure>()
const question = ref(''), answer = ref(''), listening = ref(false)
const { speaking, failed, play, stop } = useReportSpeech()
const voiceError = ref('')
let tagAbort: AbortController | undefined, dataAbort: AbortController | undefined
let recognition: Recognition | undefined
const speech = window as SpeechWindow
const canListen = Boolean(speech.SpeechRecognition || speech.webkitSpeechRecognition)
const siteName = computed(() => props.sites.find(item => item.id === site.value)?.name || site.value)
const equipments = computed(() => [...new Set(tags.value.map(item => item.equipment_id))].sort())
const available = computed(() => tags.value.filter(item => !equipment.value || item.equipment_id === equipment.value))
const selected = computed(() => available.value.filter(item => chosen.value.includes(item.id)))
const stats = computed(() => result.value ? statistics(result.value.series) : [])
const focusStat = computed(() => stats.value[0])
const valid = computed(() => stats.value.reduce((sum, row) => sum + row.valid, 0))
const total = computed(() => stats.value.reduce((sum, row) => sum + row.count, 0))
const rows = computed(() => (result.value?.series.flatMap(({ tag, rows }) => rows.map(row => ({ tag, row }))) || [])
  .sort((a, b) => b.row.time.localeCompare(a.row.time)).slice(0, 30))
const latest = computed(() => rows.value.find(item => item.tag.id === focusStat.value?.tag.id && validValue(item.row)))
const date = (value: string) => new Date(value).toLocaleString(language.value === 'tr' ? 'tr-TR' : 'en-GB', { timeZone: 'UTC', dateStyle: 'short', timeStyle: 'short' })

watch(site, async (id, previous, cleanup) => {
  tagAbort?.abort(); dataAbort?.abort()
  if (previous) stopVoice()
  tags.value = []; chosen.value = []; equipment.value = ''; result.value = undefined; answer.value = ''; tagError.value = undefined
  loadingTags.value = false; loading.value = false; error.value = undefined; voiceError.value = ''
  if (!id) return
  const controller = new AbortController(); tagAbort = controller
  cleanup(() => controller.abort())
  loadingTags.value = true
  try {
    const response = await request<{ database: string; tags: Tag[] }>('/dataport/tags', 'POST', { filters: {}, limit: 200 }, controller.signal, id)
    if (controller.signal.aborted) return
    tags.value = response.tags.filter(item => item.active).map(item => ({ ...item, site: id, plant: siteName.value, database: response.database }))
    if (tags.value.length) chosen.value = [tags.value[0].id]
  } catch (cause) { if (!controller.signal.aborted) tagError.value = requestFailure(cause) }
  finally { if (!controller.signal.aborted) loadingTags.value = false }
}, { immediate: true })
watch(equipment, () => { chosen.value = []; result.value = undefined })
function toggle(id: string) {
  chosen.value = chosen.value.includes(id) ? chosen.value.filter(value => value !== id) : [...chosen.value, id].slice(0, 4)
  result.value = undefined; answer.value = ''
}
async function load() {
  dataAbort?.abort()
  if (!site.value || !selected.value.length) return
  const controller = new AbortController(); dataAbort = controller
  loading.value = true; error.value = undefined; answer.value = ''
  const end = new Date(), start = new Date(end.getTime() - hours.value * 3600000)
  try {
    const response = await request<{ series: { id: string; rows: Result['series'][number]['rows'] }[] }>('/dataport/query', 'POST',
      { start: start.toISOString(), end: end.toISOString(), mode: 'time_weighted', interval: interval.value, tags: selected.value.map(item => item.id) }, controller.signal, site.value)
    if (controller.signal.aborted) return
    const byId = new Map(response.series.map(item => [item.id, item.rows]))
    result.value = { start: start.toISOString(), end: end.toISOString(), mode: 'time_weighted', interval: interval.value,
      series: selected.value.map(tag => ({ tag, rows: byId.get(tag.id) || [] })) }
  } catch (cause) { if (!controller.signal.aborted) error.value = requestFailure(cause) }
  finally { if (!controller.signal.aborted) loading.value = false }
}
watch([chosen, hours, interval], (_value, _old, cleanup) => {
  if (!selected.value.length) { result.value = undefined; return }
  if (hours.value === 720 && interval.value === '1m' && selected.value.length > 2) interval.value = '5m'
  const timer = window.setTimeout(() => void load(), 220)
  cleanup(() => window.clearTimeout(timer))
}, { deep: true })
function sayAnswer(value: string) {
  recognition?.stop()
  voiceError.value = ''
  return play(value, language.value, signal => siteSpeech(site.value, value, signal))
}
function ask() {
  answer.value = answerQuestion(question.value, result.value, language.value === 'tr')
  void sayAnswer(answer.value)
}
function listen() {
  if (listening.value) { recognition?.stop(); return }
  const Engine = speech.SpeechRecognition || speech.webkitSpeechRecognition
  if (!Engine) return
  voiceError.value = ''
  recognition = new Engine(); recognition.lang = language.value === 'tr' ? 'tr-TR' : 'en-GB'
  recognition.onresult = event => { question.value = event.results[0]?.[0]?.transcript || ''; if (question.value) ask() }
  recognition.onerror = () => { voiceError.value = text('Mikrofon kullanılamadı.', 'The microphone is unavailable.'); listening.value = false }
  recognition.onend = () => { listening.value = false }
  try { recognition.start(); listening.value = true } catch { listening.value = false; voiceError.value = text('Mikrofon kullanılamadı.', 'The microphone is unavailable.') }
}
function stopVoice() {
  recognition?.stop()
  stop()
}
function toggleSpeech() { if (speaking.value) stopVoice(); else if (answer.value) void sayAnswer(answer.value) }
onBeforeUnmount(() => { tagAbort?.abort(); dataAbort?.abort(); stopVoice() })
function setSite(id: string) { void router.replace({ path: route.path, query: { ...route.query, site: id } }) }
</script>

<template>
  <div class="reports stack">
    <header class="report-intro"><div><h2>{{ text('Ölçüm raporu', 'Measurement report') }}</h2><p>{{ siteName }} <span aria-hidden="true">/</span> {{ text('İşletme analizi', 'Operations analysis') }}</p></div><span class="report-live"><i aria-hidden="true" />{{ text('Tesis verisi', 'Facility data') }}</span></header>
    <section class="panel report-filters" :aria-label="text('Rapor dilimleyicileri', 'Report slicers')">
      <div class="report-filter-grid">
        <label>{{ text('Tesis', 'Plant') }}<select :value="site" @change="setSite(($event.target as HTMLSelectElement).value)"><option v-for="item in sites" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
        <label>{{ text('Ekipman', 'Equipment') }}<select v-model="equipment"><option value="">{{ text('Tümü', 'All') }}</option><option v-for="id in equipments" :key="id">{{ id }}</option></select></label>
        <label>{{ text('Dönem', 'Period') }}<select v-model.number="hours"><option :value="1">{{ text('Son 1 saat', 'Last hour') }}</option><option :value="24">{{ text('Son 24 saat', 'Last 24 hours') }}</option><option :value="168">{{ text('Son 7 gün', 'Last 7 days') }}</option><option :value="720">{{ text('Son 30 gün', 'Last 30 days') }}</option></select></label>
        <label>{{ text('Örnekleme', 'Resolution') }}<select v-model="interval"><option value="1m">1 {{ text('dakika', 'minute') }}</option><option value="5m">5 {{ text('dakika', 'minutes') }}</option><option value="15m">15 {{ text('dakika', 'minutes') }}</option><option value="1h">1 {{ text('saat', 'hour') }}</option></select></label>
      </div>
      <div class="report-tags"><strong>{{ text('Ölçümler', 'Measurements') }}</strong><span v-if="loadingTags">{{ text('Yükleniyor…', 'Loading…') }}</span><label v-for="tag in available" :key="tag.id"><input type="checkbox" :checked="chosen.includes(tag.id)" :disabled="!chosen.includes(tag.id) && chosen.length >= 4" @change="toggle(tag.id)" />{{ tag.name }} <small>{{ tag.unit }} · {{ tag.equipment_id }}</small></label><p v-if="!loadingTags && !available.length">{{ text('Bu kapsamda ölçüm yok.', 'No measurements in this scope.') }}</p></div>
      <div class="report-filter-footer"><span>{{ text('4 ölçüme kadar · UTC', 'Up to 4 metrics · UTC') }}</span><button type="button" class="button" :disabled="loading || !selected.length" @click="load"><RefreshCw :size="15" />{{ loading ? text('Yükleniyor…', 'Loading…') : text('Güncelle', 'Refresh') }}</button></div>
      <p v-if="tagError || error" role="alert" class="notice error">{{ (tagError || error)?.message }}</p>
    </section>
    <template v-if="result">
      <div class="report-kpis panel">
        <article><span>{{ text('Son iyi değer', 'Latest good value') }}</span><strong>{{ latest ? number(latest.row.value, 2) : '—' }} <small>{{ latest?.row.unit }}</small></strong><small>{{ focusStat?.tag.name }} · {{ latest ? date(latest.row.time) + ' UTC' : '—' }}</small></article>
        <article><span>{{ text('Dönem ortalaması', 'Period average') }}</span><strong>{{ number(focusStat?.mean, 2) }} <small>{{ focusStat?.unit }}</small></strong><small>{{ focusStat?.tag.name }} · {{ text('iyi kayıtlar', 'good readings') }}</small></article>
        <article><span>{{ text('Veri kalitesi', 'Data quality') }}</span><strong>{{ total ? number(valid / total * 100, 0) : '—' }}<small>%</small></strong><small>{{ number(valid, 0) }} / {{ number(total, 0) }} {{ text('iyi kayıt', 'good readings') }}</small></article>
      </div>
      <div class="report-main">
        <section class="panel report-chart"><div class="report-section-head"><div><h3>{{ text('Ölçüm eğrisi', 'Measurement trend') }}</h3><p>{{ date(result.start) }} — {{ date(result.end) }} UTC</p></div><span class="report-chart-count">{{ selected.length }} {{ text('seri', 'series') }}</span></div><ResultChart :result="result" format="locale" /></section>
        <section class="panel report-voice"><div class="report-voice-head"><span class="report-voice-mark"><Volume2 :size="19" /></span><span>EMA <small>{{ text('Rapor asistanı', 'Report assistant') }}</small></span></div><h3>{{ text('Veriye sor', 'Ask your data') }}</h3><p>{{ text('Ortalama, en yüksek, en düşük veya son değeri sesli sorun.', 'Ask for the average, maximum, minimum or latest value.') }}</p><div class="report-prompts"><button type="button" @click="question = text('En yüksek değer kaç?', 'What is the maximum?'); ask()">{{ text('En yüksek değer', 'Maximum value') }}</button><button type="button" @click="question = text('Ortalama kaç?', 'What is the average?'); ask()">{{ text('Dönem ortalaması', 'Period average') }}</button></div><form @submit.prevent="ask"><input v-model="question" :aria-label="text('Rapora soru sor', 'Ask the report')" :placeholder="text('Bir soru sorun…', 'Ask a question…')" maxlength="240" /><button type="submit" class="button" :disabled="!question.trim()">{{ text('Sor', 'Ask') }}</button><button type="button" :disabled="!canListen" :aria-label="listening ? text('Dinlemeyi durdur', 'Stop listening') : text('Sesli soru sor', 'Ask by voice')" @click="listen"><MicOff v-if="listening" :size="18" /><Mic v-else :size="18" /></button><button type="button" :disabled="!answer" :aria-label="speaking ? text('Sesi durdur', 'Stop speaking') : text('Yanıtı seslendir', 'Speak answer')" @click="toggleSpeech"><VolumeX v-if="speaking" :size="18" /><Volume2 v-else :size="18" /></button></form><p v-if="!canListen">{{ text('Sesli giriş bu tarayıcıda yok.', 'Voice input is unavailable here.') }}</p><p v-if="voiceError || failed" role="alert">{{ voiceError || text('EMA seslendirmesi şu anda kullanılamıyor.', 'Voice playback is unavailable right now.') }}</p><p v-if="answer" class="report-answer" role="status">{{ answer }}</p></section>
      </div>
      <section v-if="stats.length > 1" class="panel report-stats"><div class="report-section-head"><div><h3>{{ text('Ölçüm karşılaştırması', 'Metric comparison') }}</h3><p>{{ text('Seçili serilerin iyi kaliteli kayıtları', 'Good readings in selected series') }}</p></div></div><div class="report-stat-grid"><article v-for="item in stats" :key="item.tag.id + item.unit"><span>{{ item.tag.name }} · {{ item.tag.equipment_id }}</span><strong>{{ number(item.mean, 2) }} <small>{{ item.unit }}</small></strong><p>{{ text('En düşük', 'Min') }} {{ number(item.min, 2) }} <span aria-hidden="true">/</span> {{ text('En yüksek', 'Max') }} {{ number(item.max, 2) }}</p></article></div></section>
      <section class="panel report-detail"><div class="report-section-head"><div><h3>{{ text('Detay kayıtları', 'Detail rows') }}</h3><p>{{ text('Son 30 kayıt · UTC', 'Latest 30 rows · UTC') }}</p></div></div><div class="table-wrap" tabindex="0"><table><thead><tr><th>{{ text('Zaman', 'Time') }}</th><th>{{ text('Ölçüm', 'Metric') }}</th><th>{{ text('Ekipman', 'Equipment') }}</th><th>{{ text('Değer', 'Value') }}</th><th>{{ text('Kalite', 'Quality') }}</th></tr></thead><tbody><tr v-for="({tag,row}, index) in rows" :key="index"><td>{{ date(row.time) }}</td><td>{{ tag.name }}<small class="report-mobile-equipment">{{ tag.equipment_id }}</small></td><td>{{ tag.equipment_id }}</td><td>{{ number(row.value, 3) }} {{ row.unit }}</td><td>{{ row.quality === 'good' ? text('İyi', 'Good') : row.quality === 'bad' ? text('Kötü', 'Bad') : row.quality }}</td></tr><tr v-if="!rows.length"><td colspan="5">{{ text('Bu dönemde kayıt bulunamadı.', 'No rows in this period.') }}</td></tr></tbody></table></div></section>
    </template>
    <section v-else class="panel report-empty"><h3>{{ text('Raporunuz hazır bekliyor', 'Your report is ready to run') }}</h3><p>{{ text('Yukarıdan ölçümleri ve dönemi seçip raporu oluşturun.', 'Select metrics and a period above, then run the report.') }}</p></section>
  </div>
</template>
