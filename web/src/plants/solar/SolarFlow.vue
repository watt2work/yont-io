<script setup lang="ts">
import { computed } from 'vue'
import { ArrowDown, ArrowRight, ArrowUp, BatteryCharging, Cable, Minus, PanelsTopLeft, UtilityPole, Zap } from 'lucide-vue-next'
import { number } from '../../api'
import { t } from '../../i18n'
import { sensors } from './sensors'
import type { SensorId } from './model'

const props = defineProps<{ values: Partial<Record<SensorId, number | null>>; ids: SensorId[]; storage: boolean; selected: SensorId }>()
const emit = defineEmits<{ select: [id: SensorId] }>()
const path = [{ id: 'dc', icon: PanelsTopLeft }, { id: 'pv', icon: Zap }, { id: 'net', icon: UtilityPole }] as const
const storageState = computed(() => {
  const p = props.values.battery
  if (p == null) return { label: 'Ölçüm yok', icon: Minus }
  return p > 0 ? { label: 'Deşarj', icon: ArrowUp } : p < 0 ? { label: 'Şarj', icon: ArrowDown } : { label: 'Beklemede', icon: Minus }
})
</script>
<template>
  <section class="power-flow" :aria-label="t('Güç akışı')">
    <h3><Cable :size="16"/>{{ t('Güç akışı') }}</h3>
    <div class="power-path">
      <template v-for="(node,i) in path" :key="node.id">
        <div v-if="i" class="connection" aria-hidden="true"><i/><ArrowRight :size="13"/></div>
        <button type="button" :data-flow="node.id" :aria-pressed="selected === node.id" :disabled="!ids.includes(node.id)" @click="emit('select', node.id)">
          <component :is="node.icon" :size="15"/><span>{{ t(sensors[node.id].label) }}<b>{{ number(values[node.id],2) }} <small>MW</small></b></span></button>
      </template>
      <div v-if="storage" class="storage-branch">
        <span class="branch-wire" aria-hidden="true"/><button type="button" data-flow="battery" :aria-pressed="selected === 'battery'" :disabled="!ids.includes('battery')" @click="emit('select','battery')">
          <BatteryCharging :size="15"/><span>{{ t('Batarya aktif gücü') }}<b>{{ number(values.battery,2) }} <small>MW</small></b></span>
          <small class="direction"><component :is="storageState.icon" :size="13"/>{{ t(storageState.label) }}</small></button>
      </div>
    </div>
  </section>
</template>
<style scoped>
.power-flow { padding:12px 14px; background:var(--panel); border:1px solid var(--line); border-radius:8px; min-width:0; }
.power-flow h3 { display:flex; align-items:center; margin:0 0 10px; font-size:var(--text-md); gap:6px; }.power-flow h3 svg { color:var(--accent); }
.power-path { display:grid; grid-template-columns:minmax(0,1fr) minmax(10px,.23fr) minmax(0,1fr) minmax(10px,.23fr) minmax(0,1fr); align-items:center; }
.power-path button { width:100%; gap:7px; padding:7px; text-align:left; min-height:41px; justify-content:flex-start; background:var(--surface); }
.power-path button[aria-pressed=true] { border-color:var(--accent); background:var(--tint); }.power-path button svg { color:var(--accent); flex-shrink:0; }
.power-path button>span { display:grid; gap:2px; font-size:var(--text-xs); color:var(--dim); line-height:1.25; }.power-path b { font-size:var(--text-md); color:var(--text); font-variant-numeric:tabular-nums; }.power-path b small { font-size:var(--text-2xs); font-weight:400; }
.connection { display:flex; align-items:center; color:var(--dim); }.connection i { flex:1; border-top:1px solid currentColor; }.connection svg { margin-left:-3px; }
.storage-branch { grid-column:3 / 6; position:relative; padding-top:14px; display:flex; justify-content:center; }.storage-branch button { width:auto; min-width:60%; }
.branch-wire { position:absolute; left:50%; top:-26px; height:40px; border-left:1px solid var(--dim); }
.direction { display:flex; align-items:center; margin-left:auto; font-size:var(--text-2xs); color:var(--dim); }
@media(max-width:550px){.power-flow{padding:10px 8px}.power-path button{padding:5px;gap:4px}.power-path button>svg{display:none}.power-path button>span { font-size:var(--text-2xs); }.power-path b {font-size:var(--text-base)}}
</style>
