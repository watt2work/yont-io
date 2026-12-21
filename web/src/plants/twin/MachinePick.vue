<script setup lang="ts">
import { ArrowLeft, Focus, X } from 'lucide-vue-next'
import { t } from '../../i18n'
import type { PickReading, PickScope } from './types'

/**
 * The pick panel of every plant's machine view (HES turbine section and components, RES nacelle section and
 * components): what was clicked, its group, the live readings and, in a components view (the part on its own), the
 * scope (all, its group, it alone) and the explode of its group. The machine section shows the part in place: no
 * scope tools, only the view's own actions (the slot). The view owns the model; this panel only reports what was asked.
 */
withDefaults(defineProps<{ name: string; group: string; info?: string; scope?: PickScope; spread?: number
  /** Without a group (a station auxiliary) there is no group scope and nothing to explode. */
  grouped?: boolean; compact?: boolean; readings?: PickReading[]
  /** The scope and explode tools (the components view); off in the machine section. */
  tools?: boolean
  /** In a panel (not over the model): the part the card goes back to, as a back link in place of the close button. */
  back?: string }>(), { info: '', scope: 'all', spread: 0, grouped: true, compact: false, readings: () => [], tools: true })
const emit = defineEmits<{ close: []; scope: [next: PickScope]; spread: [amount: number]; settle: [] }>()
</script>
<template>
  <aside class="twin-pick" :class="{ compact, inline: !!back }" :aria-label="name">
    <button v-if="back" type="button" class="twin-pick-back" @click="emit('close')"><ArrowLeft :size="14"/>{{ back }}</button>
    <header>
      <h3>{{ name }}<small>{{ group }}</small></h3>
      <button v-if="!back" type="button" class="twin-pick-close" :title="t('Kapat')" :aria-label="t('Kapat')" @click="emit('close')"><X :size="15"/></button>
    </header>
    <p v-if="info">{{ info }}</p>
    <dl v-if="readings.length" class="twin-pick-values">
      <div v-for="r in readings" :key="r.id"><dt><code>{{ r.tag }}</code> {{ r.name }}</dt><dd>{{ r.value }} <small>{{ r.unit }}</small></dd></div>
    </dl>
    <div v-if="tools" class="twin-seg twin-pick-scope" role="group" :aria-label="t('Görünüm')">
      <button type="button" :aria-pressed="scope==='all'" @click="emit('scope','all')">{{ t('Tümü') }}</button>
      <button v-if="grouped" type="button" :aria-pressed="scope==='group'" @click="emit('scope','group')">{{ t('Grubu') }}</button>
      <button type="button" :aria-pressed="scope==='only'" @click="emit('scope','only')"><Focus :size="13"/>{{ t('Yalnız bu') }}</button>
    </div>
    <label v-if="tools && grouped && scope!=='only'" class="twin-pick-range">
      <span>{{ t('Ayrıştır') }}</span>
      <input :value="spread" type="range" min="0" max="1" step="0.05" :aria-label="t('Ayrıştırma miktarı')"
        @input="emit('spread', Number(($event.target as HTMLInputElement).value))" @change="emit('settle')">
      <output>{{ t('%{n}', { n: Math.round(spread * 100) }) }}</output>
    </label>
    <slot/>
  </aside>
</template>
