<script setup lang="ts">
import { computed } from 'vue'
import { number, percent } from '../format'
import { t } from '../i18n'
import { type ConditionSignal, type Confidence, HORIZON_DAYS, type MaintenanceItem, maintenanceForecasts, repeatedFaults, TREND_WINDOW, washAdvice } from '../layers/3-calc'
import { history, HISTORY_DAYS, selectUnit, washCost, washPrice } from './state'
import { daysText, limitName, NEAR_DAYS, signalName } from './units'

// Maintenance from many days: what is heading to a limit and when (predictive maintenance), which inverter keeps
// stopping, and when a wash pays for itself. The days are a sample history the simulator makes up, ending on the
// chosen date; they do not follow the alarms raised for that day.
const items = computed(() => maintenanceForecasts(history.value))
const repeats = computed(() => repeatedFaults(history.value))
const wash = computed(() => washAdvice(history.value, washPrice.value, washCost.value))

const actionOf = (signal: ConditionSignal) =>
  ({
    insulation: t('Kuru bir günde DC girişlerini yalıtım ölçümüyle sınayın; kaçak yapan string\'i trip olmadan ayırın.'),
    heatsink: t('Filtre, fan ve soğutucu bakımını güç düşürme başlamadan planlayın.'),
    oil: t('Radyatör, fan ve yağ seviyesi; alarm gelmeden bakım planlayın, gerekirse yükü sınırlayın.'),
  })[signal]
const confidenceName = (confidence: Confidence) => ({ high: t('yüksek güven'), medium: t('orta güven'), low: t('düşük güven') })[confidence]
const value = (item: MaintenanceItem, v: number) => (item.signal === 'insulation' ? `${number(v, 0)} kΩ` : `${number(v, 1)} °C`)
const rate = (item: MaintenanceItem) =>
  item.signal === 'insulation' ? `${number(item.forecast.perDay * 100, 1)} %/${t('gün')}` : `${item.forecast.perDay > 0 ? '+' : ''}${number(item.forecast.perDay, 2)} °C/${t('gün')}`

// A small chart per row: the days so far, the trend ahead to the limit (dashed), and the limit itself.
const SW = 150, SH = 38
function spark(item: MaintenanceItem) {
  const n = item.values.length
  const ahead = item.forecast.days !== null ? Math.min(20, Math.ceil(item.forecast.days)) : 0
  const span = n - 1 + ahead
  const shown = item.values.filter((v) => Number.isFinite(v))
  const low = Math.min(item.limit, ...shown), high = Math.max(item.limit, ...shown)
  const x = (k: number) => (k / Math.max(1, span)) * SW
  const y = (v: number) => SH - 3 - ((v - low) / Math.max(1e-9, high - low)) * (SH - 6)
  const line = item.values.map((v, k) => (Number.isFinite(v) ? `${x(k).toFixed(1)},${y(v).toFixed(1)}` : '')).filter(Boolean).join(' ')
  const trend = ahead > 0 ? `${x(n - 1).toFixed(1)},${y(item.forecast.now).toFixed(1)} ${x(n - 1 + (item.forecast.days ?? 0)).toFixed(1)},${y(item.limit).toFixed(1)}` : ''
  return { line, trend, limitY: y(item.limit), todayX: x(n - 1) }
}
const mwh = (kwh: number) => `${number(kwh / 1000, 1)} MWh`
const money = (amount: number) => number(amount, 0)
</script>

<template>
  <div class="perf maint">
    <p class="note">
      {{ t('Son') }} {{ HISTORY_DAYS }} {{ t('gün, benzetilmiş örnek geçmiş') }} ({{ history.dates[0] }} – {{ history.dates[history.dates.length - 1] }}).
      {{ t('Trend son') }} {{ TREND_WINDOW }} {{ t('güne Theil–Sen doğrusuyla uydurulur; tahmin en çok') }} {{ HORIZON_DAYS }} {{ t('gün ileriye bakar. Bugün için oluşturduğunuz alarmlar bu geçmişe girmez.') }}
    </p>

    <h3>{{ t('Eşiğe yaklaşanlar') }}</h3>
    <p v-if="!items.length" class="note">{{ t('Hiçbir birim bir eşiğe yaklaşmıyor.') }}</p>
    <ul class="pdm">
      <li v-for="item in items" :key="`${item.unitId}${item.signal}`">
        <div class="row">
          <button type="button" class="link" @click="selectUnit(item.unitId, true)">{{ item.unitId }}</button>
          <span class="what">{{ signalName(item.signal) }}</span>
          <b class="when" :class="{ soon: item.forecast.days !== null && item.forecast.days <= NEAR_DAYS }">{{ daysText(item.forecast.days) }}</b>
        </div>
        <svg class="spark" :viewBox="`0 0 ${SW} ${SH}`" preserveAspectRatio="none">
          <title>{{ signalName(item.signal) }}: {{ t('günlük değer, trend ve eşik') }}</title>
          <line class="limit" x1="0" :x2="SW" :y1="spark(item).limitY" :y2="spark(item).limitY" />
          <line class="today" :x1="spark(item).todayX" :x2="spark(item).todayX" y1="0" :y2="SH" />
          <polyline class="own" :points="spark(item).line" />
          <polyline v-if="spark(item).trend" class="ahead" :points="spark(item).trend" />
        </svg>
        <small>
          {{ t('Bugün') }} {{ value(item, item.values[item.values.length - 1]) }} · {{ rate(item) }} · {{ limitName(item.signal) }} {{ value(item, item.limit) }} ·
          {{ confidenceName(item.forecast.confidence) }}
        </small>
        <small class="do">{{ actionOf(item.signal) }}</small>
      </li>
    </ul>

    <h3>{{ t('Tekrarlayan duruşlar') }}</h3>
    <p v-if="!repeats.length" class="note">{{ t('Bu dönemde birden fazla duran inverter yok.') }}</p>
    <table v-else class="repeat">
      <thead>
        <tr><th>{{ t('İnverter') }}</th><th>{{ t('Duruş') }}</th><th title="Mean time to repair">MTTR</th><th title="Mean time between failures">MTBF</th><th>{{ t('Aralar (gün)') }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="r in repeats" :key="r.unitId">
          <td><button type="button" class="link" @click="selectUnit(r.unitId, true)">{{ r.unitId }}</button></td>
          <td>{{ r.count }}<small v-if="r.faults === r.count"> ({{ t('arıza') }})</small></td>
          <td>{{ number(r.mttrHours, 1) }} {{ t('sa') }}</td>
          <td>{{ number(r.mtbfHours, 0) }} {{ t('sa') }}</td>
          <td>{{ r.gaps.join(' → ') }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="repeats.some((r) => r.gaps.length >= 2 && r.gaps[r.gaps.length - 1] < r.gaps[0])" class="note">
      {{ t('Aralar kısalıyor: aynı arıza büyüyor. Arıza kodlarıyla kök neden incelemesi (root cause analysis) yapın, garanti kapsamındaysa üreticiye bildirin.') }}
    </p>

    <h3>{{ t('Kirlenme ve yıkama') }}</h3>
    <div class="wash">
      <label>{{ t('Enerji fiyatı (birim/MWh)') }} <input v-model.number="washPrice" type="number" min="0" step="5"></label>
      <label>{{ t('Bir yıkamanın maliyeti (birim)') }} <input v-model.number="washCost" type="number" min="0" step="500"></label>
    </div>
    <div class="tiles">
      <div><small>{{ t('Kirlenme kaybı bugün') }}</small><b>{{ percent(wash.lossShare) }}</b><span>{{ mwh(wash.lossNowKwh) }}/{{ t('gün') }}</span></div>
      <div><small>{{ t('Son yağmurdan beri') }} ({{ wash.sinceDays }} {{ t('gün') }})</small><b>{{ mwh(wash.sinceKwh) }}</b><span>{{ money(wash.sinceValue) }} {{ t('birim') }}</span></div>
    </div>
    <p class="verdict" :class="{ go: wash.paysNow }">
      <template v-if="wash.paysNow">{{ t('Yıkama şimdi kendini öder: son yağmurdan beri kaybedilen enerji bir yıkamanın maliyetini geçti.') }}</template>
      <template v-else-if="wash.daysToPay !== null">{{ t('Yıkama yaklaşık') }} {{ wash.daysToPay }} {{ t('gün sonra kendini öder (yağmur yağmazsa).') }}</template>
      <template v-else>{{ t('Bu hızla kirlenme, bir yıkamayı') }} {{ HORIZON_DAYS }} {{ t('gün içinde ödemiyor.') }}</template>
    </p>
    <p class="note">{{ t('Kural: kirlenme düzenli artarken, son temizlikten beri kaybedilen enerjinin değeri bir yıkamanın maliyetine ulaşınca yıkamak toplam maliyeti en aza indirir. Son temizlik, hava istasyonunun yağış ölçerinin gördüğü son yağmurdur.') }}</p>
  </div>
</template>
