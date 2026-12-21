<script setup lang="ts">
import { computed } from 'vue'
import { clock, kwp, number, percent } from '../format'
import { t } from '../i18n'
import {
  capacityAt, controllerId, controllerOfStructure, controllersOnStation, inverterId, invertersOnStation, locate, PLANT_ID, ratings, stationId, stringId,
  stringKwp, stringsPerStructure, structureId, structuresOnStation, structuresPerInverter, type Unit,
} from '../layers/1-equipment'
import { sunAt, trackerAngleDeg } from '../layers/2-site'
import { alarmPoint, alarmsFor, CONDITION_RULES, ISO_TRIP_KOHM, measuredInsulation, measuredInverterC } from '../layers/3-calc'
import { date, findings, forecasts, fullDay, hour, plant, raise, selectUnit, selection, tab } from './state'
import { cableName, conditionText, daysText, limitName, lossName, NEAR_DAYS, ruleName, sensorName, severityName, signalName, unitName } from './units'

const emit = defineEmits<{gridView: []}>()
const unit = computed<Unit | null>(() => locate(plant.value, selection.value))

const angleText = computed(() => {
  const p = plant.value
  if (p.structure.kind !== 'tracker') return ''
  const sun = sunAt(date.value, hour.value)
  const angle = trackerAngleDeg(sun, p.structure.maxAngleDeg)
  return sun.up <= 0.02 ? t('yatay (gece)') : `${number(Math.abs(angle), 0)}° ${angle >= 0 ? t('doğuya') : t('batıya')}`
})

const rows = computed<[string, string][]>(() => {
  const p = plant.value, u = unit.value
  if (!u) return []
  const r = ratings(p), tracker = p.structure.kind === 'tracker'
  const structure = tracker ? t('Tracker') : t('Tabla')
  const acKW = (n: number) => `${number(n * p.inverter.acKW, 0)} kW`
  const more = (list: [string, string][]) => (tracker ? list : [])
  switch (u.type) {
    case 'plant': return [
      [t('Hedef AC kapasite'), `${number(p.exportMW, 1)} MW`], [t('DC kapasite'), kwp(r.dcKwp)], [t('DC/AC oranı'), number(r.dcAcRatio, 2)],
      [t('OG istasyonu'), number(r.stations, 0)], [t('İnverter'), number(p.inverters, 0)], [t('String'), number(r.strings, 0)], [t('Modül'), number(r.modules, 0)],
      [structure, number(r.structures, 0)], ...more([[t('Motor'), number(r.motors, 0)], [t('Kontrol ünitesi'), number(r.controllers, 0)]]),
      [t('Hava istasyonu'), number(p.weatherStations, 0)], [t('Bağlantı gerilimi'), `${number(p.poiKV, 0)} kV`], [t('OG seviyesi'), `${number(p.transformer.hvKV, 1)} kV`],
    ]
    case 'station': return [
      [t('İnverter'), number(invertersOnStation(p, u.station), 0)], [t('AC kapasite'), acKW(invertersOnStation(p, u.station))], [t('DC kapasite'), kwp(capacityAt(p, u))],
      [t('Trafo'), t(p.transformer.label)], [structure, number(structuresOnStation(p, u.station), 0)], ...more([[t('Kontrol ünitesi'), number(controllersOnStation(p, u.station), 0)]]),
    ]
    case 'inverter': return [
      [t('Model'), t(p.inverter.label)], [t('AC güç'), acKW(1)], [t('DC kapasite'), kwp(capacityAt(p, u))], [t('DC/AC oranı'), number(capacityAt(p, u) / p.inverter.acKW, 2)],
      [t('String'), number(p.stringsPerInverter, 0)], [t('MPPT başına string'), number(Math.ceil(p.stringsPerInverter / p.inverter.mppts), 0)], [structure, number(structuresPerInverter(p), 0)],
    ]
    case 'structure': {
      const per = stringsPerStructure(p), first = (u.index - 1) * per + 1
      const rest: [string, string][] = tracker
        ? [[t('Motor'), t('kendi motoru var')], [t('Kontrol ünitesi'), controllerId(u.station, controllerOfStructure(p, u.local, u.index))], [t('Açı'), angleText.value]]
        : [[t('Eğim'), `${number(p.structure.kind === 'fixed' ? p.structure.tiltDeg : 0, 0)}°`]]
      return [
        [t('Modül'), number(p.structure.modules, 0)], [t('String'), `S${String(first).padStart(2, '0')}–S${String(first + per - 1).padStart(2, '0')}`],
        [t('DC kapasite'), kwp(capacityAt(p, u))], ...rest,
      ]
    }
    case 'string': return [
      [t('Modül'), number(p.stringModules, 0)], [t('DC kapasite'), kwp(capacityAt(p, u))],
      [t('Açık devre gerilimi'), `${number(p.stringModules * p.module.voc, 0)} V`], [t('Çalışma gerilimi'), `${number(p.stringModules * p.module.vmp, 0)} V`],
    ]
    case 'controller': return [[t('Bağlı tracker'), number(capacityAt(p, u) / (stringsPerStructure(p) * stringKwp(p)), 0)], [t('DC kapasite'), kwp(capacityAt(p, u))]]
    case 'weather': return [[t('Model'), t(p.weather.label)], ...p.weather.sensors.map((s): [string, string] => [sensorName(s), '✓'])]
  }
})

// Parts a reader can step into from here.
const children = computed<string[]>(() => {
  const p = plant.value, u = unit.value
  if (!u) return []
  if (u.type === 'station') {
    return [
      ...Array.from({ length: invertersOnStation(p, u.station) }, (_, i) => inverterId(u.station, i + 1)),
      ...Array.from({ length: controllersOnStation(p, u.station) }, (_, i) => controllerId(u.station, i + 1)),
    ]
  }
  if (u.type === 'inverter') return Array.from({ length: structuresPerInverter(p) }, (_, i) => structureId(p, u.station, u.local, i + 1))
  if (u.type === 'structure') {
    const per = stringsPerStructure(p)
    return Array.from({ length: per }, (_, i) => stringId(u.station, u.local, (u.index - 1) * per + i + 1))
  }
  if (u.type === 'plant') return Array.from({ length: ratings(p).stations }, (_, i) => stationId(i + 1))
  return []
})
const short = (id: string) => id.slice(id.lastIndexOf('.') + 1)
const parent = computed(() => {
  const parts = selection.value.split('.')
  return parts.length > 1 ? parts.slice(0, -1).join('.') : selection.value === PLANT_ID ? '' : PLANT_ID
})

const kinds = computed(() => (unit.value ? alarmsFor(plant.value).filter((kind) => kind.scope === unit.value?.type) : []))

// The condition of an inverter or a station's transformer: its temperature through the day against the median of its
// peers, its morning insulation, and the maintenance warnings the rules raise on it.
const median = (values: number[]) => {
  const sorted = values.filter((value) => Number.isFinite(value)).sort((a, b) => a - b)
  if (!sorted.length) return Number.NaN
  const mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}
const SPARK = { w: 260, h: 56 }
const condition = computed(() => {
  const day = fullDay.value, u = unit.value
  if (!u || (u.type !== 'inverter' && u.type !== 'station')) return null
  let own: Float64Array, all: Float64Array[]
  let insulation: { own: number, peers: number } | null = null
  if (u.type === 'inverter') {
    const i = day.ids.indexOf(selection.value)
    if (i < 0) return null
    all = day.ids.map((_, j) => measuredInverterC(day, j))
    own = all[i]
    insulation = { own: measuredInsulation(day, i), peers: median(day.ids.map((_, j) => measuredInsulation(day, j))) }
  } else {
    const k = day.stationIds.indexOf(selection.value)
    if (k < 0) return null
    all = day.transformerC
    own = all[k]
  }
  const peers = Array.from(own, (_, s) => median(all.map((series) => series[s])))
  const values = [...own, ...peers].filter((value) => Number.isFinite(value))
  const low = Math.min(...values), high = Math.max(...values)
  const x = (s: number) => (s / Math.max(1, own.length - 1)) * SPARK.w
  const y = (value: number) => SPARK.h - 4 - ((value - low) / Math.max(1, high - low)) * (SPARK.h - 8)
  const line = (series: ArrayLike<number>) =>
    Array.from(series, (value, s) => (Number.isFinite(value) ? `${x(s).toFixed(1)},${y(value).toFixed(1)}` : '')).filter(Boolean).join(' ')
  const at = Math.max(0, Math.min(own.length - 1, day.hours.findIndex((h) => h >= hour.value)))
  return {
    label: u.type === 'inverter' ? t('Soğutucu sıcaklığı') : t('Trafo yağ sıcaklığı'),
    now: own[at], peersNow: peers[at], high: Math.max(...Array.from(own).filter((value) => Number.isFinite(value))),
    ownLine: line(own), peersLine: line(peers), cursor: x(at), insulation,
    warnings: findings.value.filter((finding) => CONDITION_RULES.has(finding.rule) && finding.unitId === selection.value),
    ahead: forecasts.value.filter((item) => item.unitId === selection.value),
  }
})
const temp = (value: number) => (Number.isFinite(value) ? `${number(value, 1)} °C` : '–')
const share = computed(() => (unit.value ? capacityAt(plant.value, unit.value) / ratings(plant.value).dcKwp : 0))
</script>

<template>
  <div v-if="unit" class="inspect">
    <div class="head">
      <small>{{ unitName(unit, plant) }}</small>
      <h3>{{ selection }}</h3>
      <button v-if="unit.type === 'plant'" type="button" class="chip" @click="emit('gridView')">{{ t('Şebeke bağlantısını göster') }}</button>
      <button v-if="parent" type="button" class="link" @click="selectUnit(parent, true)">↑ {{ t('Bir üst düzey') }}: {{ parent }}</button>
    </div>
    <dl class="kv">
      <template v-for="[label, value] in rows" :key="label">
        <dt>{{ label }}</dt>
        <dd>{{ value }}</dd>
      </template>
    </dl>

    <template v-if="children.length">
      <h4>{{ unit.type === 'plant' ? t('OG istasyonları') : t('Bağlı birimler') }}</h4>
      <div class="chips">
        <button v-for="id in children" :key="id" type="button" class="chip" @click="selectUnit(id, true)">{{ short(id) }}</button>
      </div>
    </template>

    <template v-if="condition">
      <h4>{{ t('Durum sinyalleri') }}</h4>
      <dl class="kv">
        <dt>{{ condition.label }} ({{ clock(hour) }})</dt>
        <dd>{{ temp(condition.now) }} · {{ t('eşler') }} {{ temp(condition.peersNow) }}</dd>
        <dt>{{ t('Gün içinde en yüksek') }}</dt>
        <dd>{{ temp(condition.high) }}</dd>
        <template v-if="condition.insulation">
          <dt>{{ t('Sabah yalıtım direnci') }}</dt>
          <dd>{{ Number.isFinite(condition.insulation.own) ? `${number(condition.insulation.own, 0)} kΩ` : '–' }} · {{ t('eşler') }} {{ number(condition.insulation.peers, 0) }} kΩ · {{ t('açma') }} {{ ISO_TRIP_KOHM }} kΩ</dd>
        </template>
      </dl>
      <svg class="spark" :viewBox="`0 0 ${SPARK.w} ${SPARK.h}`" preserveAspectRatio="none">
        <title>{{ condition.label }}: {{ t('bu birim ve eşlerin ortancası') }}</title>
        <polyline class="peers" :points="condition.peersLine" />
        <polyline class="own" :points="condition.ownLine" />
        <line class="cursor" :x1="condition.cursor" :x2="condition.cursor" y1="0" :y2="SPARK.h" />
      </svg>
      <p class="note"><span class="key own" /> {{ t('bu birim') }} <span class="key peers" /> {{ t('eşlerin ortancası') }}</p>
      <ul v-if="condition.warnings.length" class="warns">
        <li v-for="w in condition.warnings" :key="`${w.rule}${w.from}`">⚠ {{ ruleName(w) }} · {{ conditionText(w) }} · {{ clock(w.from) }}–{{ clock(w.to) }}</li>
      </ul>
      <p v-else-if="!condition.ahead.length" class="note">{{ t('Bakım uyarısı yok.') }}</p>
      <ul v-if="condition.ahead.length" class="warns ahead">
        <li v-for="item in condition.ahead" :key="item.signal" :class="{ near: item.forecast.days !== null && item.forecast.days <= NEAR_DAYS }">
          ⏳ {{ signalName(item.signal) }} · {{ limitName(item.signal) }}: {{ daysText(item.forecast.days) }}
          <button type="button" class="link" @click="tab = 'maintenance'">{{ t('Bakım sekmesi') }}</button>
        </li>
      </ul>
    </template>

    <h4>{{ t('Bu birimde gelebilecek alarmlar') }}</h4>
    <p v-if="!kinds.length" class="note">{{ t('Bu tür birim alarm üretmez.') }}</p>
    <ul class="kinds">
      <li v-for="kind in kinds" :key="kind.id">
        <details>
          <summary>
            <span class="dot" :class="kind.severity" :title="severityName(kind.severity)" />
            <span class="kname">{{ t(kind.name) }}</span>
            <button type="button" class="mini" @click.prevent="raise(kind, selection)">{{ t('Alarm oluştur') }}</button>
          </summary>
          <p><b>{{ t('Nokta') }}:</b> <code>{{ alarmPoint(kind, selection) }}</code> · <b>{{ t('Etkisi') }}:</b> {{ lossName(kind.loss) }}</p>
          <p v-if="kind.cables?.length"><b>{{ t('Kablolar') }}:</b> {{ kind.cables.map(cableName).join(', ') }} · {{ t('sahnede renklenir') }}</p>
          <p><b>{{ t('Ne zaman gelir') }}:</b> {{ t(kind.trigger) }}</p>
          <p><b>{{ t('Olağan nedenler') }}:</b> {{ t(kind.cause) }}</p>
          <p><b>{{ t('İlk adımlar') }}:</b> {{ t(kind.action) }}</p>
        </details>
      </li>
    </ul>
    <p v-if="kinds.length && unit.type !== 'weather'" class="note">{{ t('Alarm oluşturunca arkasındaki modüller sahnede renklenir.') }} ({{ percent(share) }} {{ t('santral payı') }})</p>
  </div>
</template>
