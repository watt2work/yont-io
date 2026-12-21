<script setup lang="ts">
import { computed, ref } from 'vue'
import { clock, energy, kw, kwp, percent } from '../format'
import { t } from '../i18n'
import { lossUpTo } from '../layers/3-calc'
import { activeAlarms, alarmLosses, clearAlarm, clearAlarms, hour, raiseSamples, risk, selectUnit, setWindow } from './state'
import { cableName, lossName, severityName } from './units'

const open = ref<number | null>(null)
// An alarm that does not cover the whole day says from when to when.
const FIRST = 4, LAST = 20
const shown = (hour: number) => Math.min(LAST, Math.max(FIRST, hour))
const windowText = (alarm: { from: number; to: number }) => (alarm.from <= FIRST && alarm.to >= LAST ? '' : ` · ${clock(alarm.from)}–${clock(alarm.to)}`)
function edit(alarm: { key: number; from: number; to: number }, which: 'from' | 'to', event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  const from = which === 'from' ? shown(value) : alarm.from, to = which === 'to' ? shown(value) : alarm.to
  if (from < to) setWindow(alarm.key, from, to)
}
const order = { critical: 0, major: 1, minor: 2, info: 3 }
const list = computed(() => [...activeAlarms.value].sort((a, b) => order[a.kind.severity] - order[b.kind.severity] || a.key - b.key))
// What an alarm costs at the hour on the time bar: the AC power it takes now and the energy lost so far. The kWp is the
// capacity behind it, not a loss.
const at = (series: ArrayLike<number> | null) => (series ? lossUpTo(series, alarmLosses.value.hours, hour.value) : null)
const costs = computed(() => new Map(list.value.map((alarm) => [alarm.key, at(alarmLosses.value.one.get(alarm.key) ?? null)])))
const total = computed(() => at(alarmLosses.value.all))
/** A loss with its sign: nothing lost reads as a plain zero. */
const lost = (text: string, value: number) => (value >= 0.5 ? `−${text}` : text)
</script>

<template>
  <div class="alarms">
    <div class="bar">
      <button type="button" class="mini" @click="raiseSamples">{{ t('Örnek alarmlar ekle') }}</button>
      <button type="button" class="mini" :disabled="!list.length" @click="clearAlarms">{{ t('Temizle') }}</button>
    </div>
    <div v-if="list.length" class="risk">
      <b>{{ t('Etkilenen kapasite') }}</b>
      <span>{{ kwp(risk.kwp) }} · {{ percent(risk.share) }}</span>
      <small>{{ t('Aynı string bir kez sayılır.') }}</small>
      <small v-if="total" class="total" :title="t('Örtüşen alarmlar bir kez sayılır.')">
        {{ t('Alarmların toplam kaybı') }}: {{ t('Şu an') }} <b>{{ lost(kw(total.nowKw), total.nowKw) }}</b> · {{ t('Şu ana kadar') }} <b>{{ lost(energy(total.soFarKwh), total.soFarKwh) }}</b>
      </small>
    </div>
    <p v-else class="note">{{ t('Henüz alarm yok. Bir birim seçip "Alarm oluştur"a bas ya da örnek alarmları ekle.') }}</p>
    <ul class="alarm-list">
      <li v-for="alarm in list" :key="alarm.key">
        <div class="row">
          <span class="dot" :class="alarm.kind.severity" :title="severityName(alarm.kind.severity)" />
          <button type="button" class="what" :aria-expanded="open === alarm.key" @click="open = open === alarm.key ? null : alarm.key">
            <b>{{ t(alarm.kind.name) }}</b>
            <small>{{ alarm.unitId }} · {{ lossName(alarm.kind.loss) }}{{ windowText(alarm) }}</small>
            <small class="cost">
              <span :title="t('Alarmın arkasında kalan kurulu DC gücü ve santraldeki payı')">{{ t('Etkilenen') }} {{ kwp(alarm.kwp) }} ({{ percent(alarm.share, 2) }})</span>
              <template v-if="costs.get(alarm.key)">
                · <span :title="t('Saat çubuğundaki saatte santral çıkışından eksilen AC güç')">{{ t('Şu an') }} {{ lost(kw(costs.get(alarm.key)!.nowKw), costs.get(alarm.key)!.nowKw) }}</span>
                · <span :title="t('Alarm başladığından saat çubuğundaki saate kadar kaybedilen enerji')">{{ t('Şu ana kadar') }} {{ lost(energy(costs.get(alarm.key)!.soFarKwh), costs.get(alarm.key)!.soFarKwh) }}</span>
              </template>
              <span v-else :title="t('Bu alarm türü henüz üretim hesabına katılmıyor.')"> · {{ t('Kayıp hesaplanmıyor') }}</span>
            </small>
          </button>
          <button type="button" class="mini" @click="selectUnit(alarm.unitId, true)">{{ t('Git') }}</button>
          <button type="button" class="x" :aria-label="t('Kaldır')" @click="clearAlarm(alarm.key)">×</button>
        </div>
        <div v-if="open === alarm.key" class="more">
          <div class="window">
            <label>{{ t('Başlangıç') }} <input type="number" :min="FIRST" :max="LAST" step="0.25" :value="shown(alarm.from)" @change="edit(alarm, 'from', $event)" /></label>
            <label>{{ t('Bitiş') }} <input type="number" :min="FIRST" :max="LAST" step="0.25" :value="shown(alarm.to)" @change="edit(alarm, 'to', $event)" /></label>
            <small>{{ t('Yerel güneş saati; benzetim bu saatler arasında etkiler.') }}</small>
          </div>
          <p v-if="alarm.kind.cables?.length"><b>{{ t('Kablolar') }}:</b> {{ alarm.kind.cables.map(cableName).join(', ') }}</p>
          <p><b>{{ t('Ne zaman gelir') }}:</b> {{ t(alarm.kind.trigger) }}</p>
          <p><b>{{ t('Olağan nedenler') }}:</b> {{ t(alarm.kind.cause) }}</p>
          <p><b>{{ t('İlk adımlar') }}:</b> {{ t(alarm.kind.action) }}</p>
        </div>
      </li>
    </ul>
  </div>
</template>
