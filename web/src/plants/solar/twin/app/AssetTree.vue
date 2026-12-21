<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { number } from '../format'
import { t } from '../i18n'
import {
  controllerId, controllersOnStation, inverterId, inverterKwp, invertersOnStation, PLANT_ID, stationId, stationsOf, structureId, structuresPerInverter,
  weatherId,
} from '../layers/1-equipment'
import { expanded, plant, selection, selectUnit } from './state'

type Row = { id: string; label: string; meta: string; depth: number; expandable: boolean; open: boolean }

// The tree is cut from the plant: stations, then their inverters and controllers, then an inverter's structures.
const rows = computed<Row[]>(() => {
  const p = plant.value, out: Row[] = []
  const open = (id: string) => expanded.has(id)
  out.push({ id: PLANT_ID, label: t('Santral'), meta: '', depth: 0, expandable: true, open: open(PLANT_ID) })
  if (!open(PLANT_ID)) return out
  const trackers = p.structure.kind === 'tracker'
  for (let s = 1; s <= stationsOf(p); s++) {
    const sid = stationId(s), inverters = invertersOnStation(p, s)
    out.push({ id: sid, label: sid, meta: t('{n} inverter', { n: inverters }), depth: 1, expandable: true, open: open(sid) })
    if (!open(sid)) continue
    for (let c = 1; c <= controllersOnStation(p, s); c++) out.push({ id: controllerId(s, c), label: `NCU${c}`, meta: t('kontrol ünitesi'), depth: 2, expandable: false, open: false })
    for (let i = 1; i <= inverters; i++) {
      const iid = inverterId(s, i)
      out.push({ id: iid, label: `INV${String(i).padStart(2, '0')}`, meta: `${number(inverterKwp(p), 0)} kWp`, depth: 2, expandable: true, open: open(iid) })
      if (!open(iid)) continue
      for (let k = 1; k <= structuresPerInverter(p); k++) out.push({ id: structureId(p, s, i, k), label: `${trackers ? 'TK' : 'TB'}${String(k).padStart(2, '0')}`, meta: '', depth: 3, expandable: false, open: false })
    }
  }
  for (let m = 1; m <= p.weatherStations; m++) out.push({ id: weatherId(m), label: weatherId(m), meta: t('hava istasyonu'), depth: 1, expandable: false, open: false })
  return out
})

function toggle(row: Row) {
  if (expanded.has(row.id)) expanded.delete(row.id)
  else expanded.add(row.id)
}

// Keep the selected row in view when the scene or another list changes the selection.
watch(selection, async (id) => {
  await nextTick()
  document.querySelector(`[data-id="${id}"]`)?.scrollIntoView({ block: 'nearest' })
})
</script>

<template>
  <section class="panel tree">
    <h2>{{ t('Varlıklar') }}</h2>
    <ul>
      <li v-for="row in rows" :key="row.id" :data-id="row.id" :class="{ on: row.id === selection }" :style="{ paddingLeft: `${8 + row.depth * 14}px` }">
        <button v-if="row.expandable" type="button" class="chev" :aria-label="row.open ? t('Kapat') : t('Aç')" @click="toggle(row)">{{ row.open ? '▾' : '▸' }}</button>
        <span v-else class="chev" />
        <button type="button" class="main" @click="selectUnit(row.id, true)">
          <span class="name">{{ row.label }}</span>
          <span class="meta">{{ row.meta }}</span>
        </button>
      </li>
    </ul>
  </section>
</template>
