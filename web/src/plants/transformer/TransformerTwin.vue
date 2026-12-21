<script setup lang="ts">
// A station transformer's digital twin. The twin (github.com/akyuzirem/transformer-twin) runs outside yont.io and
// sends its results beside the measurements; this view reads both from the historian and changes nothing.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { chartSeries, number, utc, type Asset } from '../../api'
import { useLoad } from '../../context'
import { t } from '../../i18n'
import { assetName } from '../../navigation'
import { agingText, band, type Channel, channels, frozen, latest, path, rows, scale, shown, symlog, verdict } from './model'
import { readOn } from './live'
import { partFor } from './scene'
import TransformerModel from './TransformerModel.vue'

const props = defineProps<{ asset: Asset; plant?: Asset; assets: Asset[]; at: number | null }>()
const router = useRouter()
const route = useRoute()
const spans = [{ hours: 1, label: 'Son 1 saat' }, { hours: 3, label: 'Son 3 saat' }]
const hours = ref(3)
const clock = ref(Date.now())
const until = computed(() => props.at ?? clock.value)
const rating = computed(() => props.asset.attributes ?? {})
const feeder = computed(() => props.assets.find(a => a.id === props.asset.connected_to))

const load = useLoad(async abort => {
  const end = until.value
  const scope = { site_id: props.asset.site_id, equipment_id: props.asset.id }
  const query = { start: new Date(end - hours.value * 3600_000).toISOString(), end: new Date(end + 1).toISOString(),
    order: 'asc' as const, limit: hours.value * 300 }
  const samples: Partial<Record<Channel, { at: number; value: number | null }[]>> = {}
  // At most five historian reads at a time.
  for (let i = 0; i < channels.length && !abort.aborted; i += 5) {
    await Promise.all(channels.slice(i, i + 5).map(async channel => {
      const page = await chartSeries({ ...scope, ...query, signal: channel }, abort)
      samples[channel] = page.samples.filter(s => !s.withdrawn && s.quality?.toLowerCase() === 'good')
        .map(s => ({ at: Date.parse(s.source_time), value: s.normalized_value }))
    }))
  }
  return rows(samples)
})
const table = computed(() => load.data.value ?? [])
const now = computed(() => latest(table.value))
const values = computed(() => shown(now.value.values))
const state = computed(() => verdict(values.value.change_verdict))
const stuck = computed(() => frozen(values.value))
const part = computed(() => partFor(now.value.values))
const lastTime = computed(() => {
  const at = now.value.when.top_oil_temperature ?? now.value.when.load_current
  return at === undefined ? undefined : new Date(at).toISOString()
})

// The chart: measured and twin top oil, the hot spot with its 90% interval; and below, the evidence for each change.
const W = 760, H = 250, E = 120, left = 46, right = 12
const x = computed(() => {
  const end = until.value, start = end - hours.value * 3600_000
  return (at: number) => left + (at - start) / (end - start) * (W - left - right)
})
const temperatures = computed(() => scale(table.value.flatMap(r => [r.values.top_oil_temperature, r.values.twin_top_oil_temperature,
  r.values.hot_spot_temperature_p05, r.values.hot_spot_temperature_p95, r.values.ambient_temperature]), 14, H - 24))
const logged = (values: (number | null)[]) => values.map(v => v === null ? null : symlog(v))
const evidence = computed(() => scale(logged([0, 2, ...table.value.flatMap(r => [r.values.change_evidence_cooling, r.values.change_evidence_sensor])]), 10, E - 20))
const balance = computed(() => scale(logged([-2, 2, ...table.value.map(r => r.values.change_balance)]), 10, E - 20))
const decades = (s: { low: number; high: number }) => [-1000, -100, -10, -1, 0, 1, 10, 100, 1000].filter(v => symlog(v) >= s.low && symlog(v) <= s.high)
const ticks = computed(() => {
  const end = until.value, step = hours.value <= 1 ? 15 * 60_000 : 30 * 60_000
  const out: number[] = []
  for (let at = Math.ceil((end - hours.value * 3600_000) / step) * step; at <= end; at += step) out.push(at)
  return out
})
const lines = computed(() => {
  const s = temperatures.value
  return {
    band: band(table.value, 'hot_spot_temperature_p05', 'hot_spot_temperature_p95', x.value, s.y),
    hot: path(table.value, 'hot_spot_temperature', x.value, s.y),
    oil: path(table.value, 'top_oil_temperature', x.value, s.y),
    twin: path(table.value, 'twin_top_oil_temperature', x.value, s.y),
    air: path(table.value, 'ambient_temperature', x.value, s.y),
    cooling: path(table.value, 'change_evidence_cooling', x.value, v => evidence.value.y(symlog(v))),
    sensor: path(table.value, 'change_evidence_sensor', x.value, v => evidence.value.y(symlog(v))),
    balance: path(table.value, 'change_balance', x.value, v => balance.value.y(symlog(v))),
  }
})
const gridTemps = computed(() => {
  const s = temperatures.value, step = s.high - s.low > 40 ? 20 : 10
  const out: number[] = []
  for (let v = Math.ceil(s.low / step) * step; v <= s.high; v += step) out.push(v)
  return out
})

function back() {
  if (feeder.value) void router.replace({ name: 'plants', query: { ...route.query, equipment: feeder.value.id } })
}
let timer: number | undefined
// The read depends on the clock: moving it on reads the newest records.
function refresh() {
  if (props.at === null && document.visibilityState === 'visible') readOn(clock, load)
}
onMounted(() => { timer = window.setInterval(refresh, 15000) })
onBeforeUnmount(() => window.clearInterval(timer))
const hm = (at: number) => utc(new Date(at).toISOString(), false).slice(0, 5)
</script>

<template>
  <section class="panel transformer-twin" :aria-label="t('Trafo ikizi')">
    <header class="panel-head">
      <div>
        <h2>{{ assetName(asset) }}</h2>
        <p>{{ plant?.name }} · {{ rating.rated_kva }} kVA · {{ rating.cooling }} · {{ rating.lv_voltage }} V
          <template v-if="feeder"> · {{ t('Besleyen') }}: {{ assetName(feeder) }}</template></p>
      </div>
      <div class="panel-actions">
        <button v-for="span in spans" :key="span.hours" type="button" :aria-pressed="hours === span.hours" @click="hours = span.hours">{{ t(span.label) }}</button>
        <button v-if="feeder" type="button" @click="back">{{ t('Santrale dön') }}</button>
      </div>
    </header>

    <p v-if="load.error.value" class="notice error" role="alert">{{ t(load.error.value) }}</p>
    <p v-else-if="load.loading.value && !table.length" class="empty" role="status">{{ t('Trafo ikizinin sonuçları yükleniyor…') }}</p>
    <p v-else-if="!table.length" class="empty">{{ t('Bu aralıkta trafodan kayıt gelmedi.') }}</p>
    <template v-else>
      <div class="verdict" :data-tone="stuck ? 'watch' : state?.tone" role="status">
        <strong>{{ stuck ? t('Üst yağ sensörü donmuş') : t(state?.label ?? 'Karar yok') }}</strong>
        <span>{{ stuck ? t('Sensör aynı değeri tekrarlıyor. İkiz bu sürede ölçümü kullanmıyor ve tahmin vermiyor.') : t(state?.detail ?? 'İkiz henüz karar vermedi.') }}</span>
        <small v-if="lastTime">{{ t('Son kayıt') }} · {{ utc(lastTime) }} UTC</small>
      </div>

      <div class="tiles">
        <div class="tile">
          <span>{{ t('Sıcak nokta') }}</span>
          <strong>{{ number(values.hot_spot_temperature) }}<template v-if="values.hot_spot_temperature !== null"> °C</template></strong>
          <small v-if="values.hot_spot_temperature_p05 !== null && values.hot_spot_temperature_p95 !== null">{{ t('%90 aralık') }} {{ number(values.hot_spot_temperature_p05) }}–{{ number(values.hot_spot_temperature_p95) }} °C</small>
          <small v-else>{{ t('İkiz şu an tahmin vermiyor') }}</small>
        </div>
        <div class="tile">
          <span>{{ t('Bağıl yaşlanma') }}</span>
          <strong>{{ number(values.relative_aging_rate, 2) }}</strong>
          <small>{{ t(agingText(values.relative_aging_rate)) }}</small>
        </div>
        <div class="tile">
          <span>{{ t('Üst yağ: ölçülen / ikiz') }}</span>
          <strong>{{ number(values.top_oil_temperature) }} / {{ number(values.twin_top_oil_temperature) }} °C</strong>
          <small>{{ t('Dış hava') }} {{ number(values.ambient_temperature) }} °C</small>
        </div>
        <div class="tile">
          <span>{{ t('Yük akımı') }}</span>
          <strong>{{ number(values.load_current, 0) }} A</strong>
          <small>{{ t('Santralin gücüyle değişir') }}</small>
        </div>
        <div class="tile">
          <span>{{ t('Soğutma (ısıl direnç)') }}</span>
          <strong>× {{ number(values.cooling_resistance_factor, 3) }}</strong>
          <small>{{ t('1: devreye almadaki soğutma') }}</small>
        </div>
        <div class="tile">
          <span>{{ t('Sensör sapması') }}</span>
          <strong>{{ number(values.oil_sensor_bias, 2) }} K</strong>
          <small>{{ t('0: sensör doğru') }}</small>
        </div>
      </div>

      <TransformerModel :kva="Number(rating.rated_kva) || 2500" :oil="values.twin_top_oil_temperature"
        :hot="values.hot_spot_temperature" :part="part"/>

      <figure class="chart">
        <figcaption>{{ t('Sıcaklıklar') }}
          <span class="key"><i class="hot"/>{{ t('Sıcak nokta ve %90 aralık') }}</span>
          <span class="key"><i class="oil"/>{{ t('Üst yağ, ölçülen') }}</span>
          <span class="key"><i class="twin"/>{{ t('Üst yağ, ikiz') }}</span>
          <span class="key"><i class="air"/>{{ t('Dış hava') }}</span>
        </figcaption>
        <svg :viewBox="`0 0 ${W} ${H}`" role="img"><title>{{ t('Sıcaklıklar') }}</title>
          <g class="grid">
            <g v-for="v in gridTemps" :key="v"><line :x1="left" :x2="W - right" :y1="temperatures.y(v)" :y2="temperatures.y(v)"/><text :x="left - 6" :y="temperatures.y(v) + 4" text-anchor="end">{{ v }}</text></g>
            <g v-for="at in ticks" :key="at"><line :x1="x(at)" :x2="x(at)" :y1="14" :y2="H - 24"/><text :x="x(at)" :y="H - 8" text-anchor="middle">{{ hm(at) }}</text></g>
          </g>
          <path class="band" :d="lines.band"/>
          <path class="hot" :d="lines.hot"/>
          <path class="air" :d="lines.air"/>
          <path class="twin" :d="lines.twin"/>
          <path class="oil" :d="lines.oil"/>
        </svg>
      </figure>

      <figure class="chart">
        <figcaption>{{ t('Değişim kanıtı (son 24 saat, eşiğe oranla)') }}
          <span class="key"><i class="cooling"/>{{ t('Soğutma') }}</span>
          <span class="key"><i class="sensor"/>{{ t('Sensör') }}</span>
          <span class="key"><i class="limit"/>{{ t('Tespit eşiği') }}</span>
        </figcaption>
        <svg :viewBox="`0 0 ${W} ${E}`" role="img"><title>{{ t('Değişim kanıtı (son 24 saat, eşiğe oranla)') }}</title>
          <g class="grid">
            <g v-for="v in decades(evidence).filter(v => v >= 0)" :key="v"><line :class="{ threshold: v === 1 }" :x1="left" :x2="W - right" :y1="evidence.y(symlog(v))" :y2="evidence.y(symlog(v))"/><text :x="left - 6" :y="evidence.y(symlog(v)) + 4" text-anchor="end">{{ v }}</text></g>
            <g v-for="at in ticks" :key="at"><line :x1="x(at)" :x2="x(at)" :y1="10" :y2="E - 20"/><text :x="x(at)" :y="E - 4" text-anchor="middle">{{ hm(at) }}</text></g>
          </g>
          <path class="cooling" :d="lines.cooling"/>
          <path class="sensor" :d="lines.sensor"/>
        </svg>
      </figure>

      <figure class="chart">
        <figcaption>{{ t('Hangi açıklama? Kanıt dengesi') }}
          <span class="key muted">{{ t('+1 üstü: soğutma · −1 altı: sensör') }}</span>
        </figcaption>
        <svg :viewBox="`0 0 ${W} ${E}`" role="img"><title>{{ t('Hangi açıklama? Kanıt dengesi') }}</title>
          <g class="grid">
            <g v-for="v in decades(balance).filter(v => v !== 0)" :key="v"><line :class="{ threshold: Math.abs(v) === 1 }" :x1="left" :x2="W - right" :y1="balance.y(symlog(v))" :y2="balance.y(symlog(v))"/><text :x="left - 6" :y="balance.y(symlog(v)) + 4" text-anchor="end">{{ v }}</text></g>
            <g v-for="at in ticks" :key="at"><line :x1="x(at)" :x2="x(at)" :y1="10" :y2="E - 20"/><text :x="x(at)" :y="E - 4" text-anchor="middle">{{ hm(at) }}</text></g>
          </g>
          <path class="balance" :d="lines.balance"/>
        </svg>
      </figure>

      <p class="small muted note">{{ t('Bu sentetik filoda bir gün 30 dakikadır. İkiz trafonun ısıl modelini ölçümlere göre izler; soğutmanın mı sensörün mü değiştiğini ayırır ve görmediği sıcak noktayı aralığıyla kestirir. Sonuçlar ikizin kendi çıktısıdır; yont.io bunları yeniden hesaplamaz.') }}</p>
    </template>
  </section>
</template>

<style scoped>
.transformer-twin { display: grid; gap: 14px; padding-bottom: 14px; }
.transformer-twin > :not(.panel-head) { margin: 0 16px; }
.verdict { display: grid; gap: 4px; padding: 12px 14px; border: 1px solid var(--line); border-left: 4px solid var(--success); border-radius: 4px; background: var(--panel); }
.verdict[data-tone='watch'] { border-left-color: var(--amber); }
.verdict[data-tone='alert'] { border-left-color: var(--danger); }
.verdict small { color: var(--dim); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
.tile { display: grid; gap: 2px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 4px; }
.tile span, .tile small { color: var(--dim); font-size: 12px; }
.tile strong { font-size: 18px; }
.chart { display: grid; gap: 6px; }
.chart figcaption { display: flex; flex-wrap: wrap; gap: 6px 14px; align-items: center; font-weight: 600; }
.key { display: inline-flex; gap: 5px; align-items: center; color: var(--dim); font-weight: 400; font-size: 12px; }
.key i { display: inline-block; width: 14px; height: 3px; border-radius: 2px; }
svg { width: 100%; height: auto; }
.grid line { stroke: var(--line); stroke-width: 1; }
.grid text { fill: var(--dim); font-size: 11px; }
.grid .threshold { stroke: var(--danger); stroke-dasharray: 4 4; }
path { fill: none; stroke-width: 2; }
path.band { fill: var(--rose); opacity: .18; stroke: none; }
.hot, .key i.hot { stroke: var(--rose); background: var(--rose); }
.oil, .key i.oil { stroke: var(--series-blue); background: var(--series-blue); }
.twin, .key i.twin { stroke: var(--amber); background: var(--amber); stroke-dasharray: 5 3; }
.air, .key i.air { stroke: var(--dim); background: var(--dim); stroke-width: 1.5; }
.cooling, .key i.cooling { stroke: var(--violet); background: var(--violet); }
.sensor, .key i.sensor { stroke: var(--cyan); background: var(--cyan); }
.balance { stroke: var(--text); }
.key i.limit { background: var(--danger); }
.note { line-height: 1.5; }
</style>
