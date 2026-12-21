<script setup lang="ts">
import { ref, watch } from 'vue'
import { CalendarDays } from 'lucide-vue-next'
import { t } from '../i18n'
import { formatTime, parseAbsolute, patternFor, type DateFormat } from './time'

const props = defineProps<{ label: string; format: DateFormat }>()
const iso = defineModel<string>({ required: true })
const draft = ref('')
let typed: string | undefined
watch([iso, () => patternFor(props.format)], ([value]) => {
  if (typed === value) { typed = undefined; return }
  if (value) draft.value = formatTime(value, props.format)
}, { immediate: true })
function type(text: string) {
  draft.value = text
  const value = parseAbsolute(text, props.format)
  typed = value !== iso.value ? value : undefined
  iso.value = value
}
function choose(day: string) {
  if (day) iso.value = day + 'T' + (iso.value.split('T')[1] || '00:00:00Z')
}
function open(event: MouseEvent) {
  const input = event.currentTarget as HTMLInputElement
  try { input.showPicker?.() } catch { /* The native indicator still accepts a click. */ }
}
</script>
<template>
  <div class="dp-field">
    <label :for="'dp-' + label">{{ t(label) }} (UTC)</label>
    <div class="dp-date-control">
      <input :id="'dp-' + label" type="text" :value="draft" :placeholder="patternFor(format) + ' HH:mm:ss'"
        required :aria-invalid="Boolean(draft && !iso)" @input="type(($event.target as HTMLInputElement).value)" />
      <span class="dp-calendar"><CalendarDays :size="17" aria-hidden="true"/>
        <input type="date" :aria-label="t('{field} için takvim', {field:t(label)})" :value="iso.slice(0,10)"
          @click="open" @change="choose(($event.target as HTMLInputElement).value)" />
      </span>
    </div>
  </div>
</template>
