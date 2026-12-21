<script setup lang="ts">
import { ScanEye, Scissors, X } from 'lucide-vue-next'
import { t } from '../../i18n'
import type { MachineCut } from './machine'

/**
 * The toolbar of every plant's machine section (HES turbine section, RES nacelle section): the focus (an × in the
 * list clears it), the section (whole, opened as built where the plant has that model, or cut by a plane), the
 * plane's position (twin/section.ts: from the eye's side, so the same position reads the same from either side) and
 * see-through housings. The section shows parts in place: taking them apart is the components view's (its card).
 * A plant adds its own tools after these (the slot).
 */
const props = defineProps<{ focus: string; focuses: { id: string; name: string }[]; whole: string; cut: MachineCut
  /** Titles of the cut buttons: what the plane cut, the whole machine and (if the plant has it) the partial section show. */
  openTitle: string; closedTitle: string; partialTitle?: string
  /** The cut's distance from the machine centre, within ±reach (metres; reach clears the whole machine). */
  offset: number; reach: number; xray: boolean }>()
const emit = defineEmits<{ focus: [id: string]; cut: [cut: MachineCut]; offset: [at: number]; xray: [on: boolean] }>()
</script>
<template>
  <div class="twin-machine-tools">
    <span class="twin-machine-focus" :data-on="focus !== 'all'">
      <select :value="focus" :aria-label="t('3B bileşen odağı')" @change="emit('focus', ($event.target as HTMLSelectElement).value)">
        <option value="all">{{ whole }}</option>
        <option v-for="item in focuses" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <button v-if="focus !== 'all'" type="button" :title="t('Odağı kaldır')" :aria-label="t('Odağı kaldır')" @click="emit('focus', 'all')"><X :size="14"/></button>
    </span>
    <div class="twin-seg" role="group" :aria-label="t('Kesit')">
      <template v-if="partialTitle">
        <button type="button" :aria-pressed="cut==='partial'" :title="partialTitle" @click="emit('cut', 'partial')"><Scissors :size="14"/>{{ t('Kısmi') }}</button>
        <button type="button" :aria-pressed="cut==='plane'" :title="openTitle" @click="emit('cut', 'plane')">{{ t('Düzlem') }}</button>
      </template>
      <button v-else type="button" :aria-pressed="cut==='plane'" :title="openTitle" @click="emit('cut', 'plane')"><Scissors :size="14"/>{{ t('Kesit açık') }}</button>
      <button type="button" :aria-pressed="cut==='whole'" :title="closedTitle" @click="emit('cut', 'whole')">{{ t('Kesit kapalı') }}</button>
    </div>
    <label v-if="cut==='plane'" class="twin-machine-range"><span>{{ t('Konum') }}</span>
      <input :value="offset" type="range" :min="-reach" :max="reach" :step="reach / 80" :aria-label="t('Kesit konumu')"
        @input="emit('offset', Number(($event.target as HTMLInputElement).value))"/></label>
    <button type="button" :aria-pressed="xray" @click="emit('xray', !xray)"><ScanEye :size="14"/>{{ t('Saydam gövde') }}</button>
    <slot/>
  </div>
</template>
