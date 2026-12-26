<script setup lang="ts">
// Eight single-digit boxes behaving like one field: paste, auto-advance, backspace and arrow keys.
import { nextTick, ref, watch } from 'vue'
import { t } from '../i18n'

const props = withDefaults(defineProps<{ length?: number; invalid?: boolean; disabled?: boolean; label: string }>(), { length: 8 })
const model = defineModel<string>({ default: '' })
const emit = defineEmits<{ complete: [code: string] }>()
const boxes = ref<HTMLInputElement[]>([])

const digits = (value: string) => value.replace(/\D/g, '').slice(0, props.length)
const at = (index: number) => model.value[index] ?? ''

function focusBox(index: number) {
  const box = boxes.value[Math.max(0, Math.min(props.length - 1, index))]
  box?.focus()
  box?.select()
}
function apply(next: string, focus: number) {
  model.value = next
  void nextTick(() => focusBox(focus))
  if (next.length === props.length) emit('complete', next)
}
function onInput(index: number, event: Event) {
  const input = event.target as HTMLInputElement
  const typed = digits((event as InputEvent).data ?? input.value)
  if (!typed) {
    input.value = at(index)
    return
  }
  // Typing into a filled box replaces it; more than one digit behaves like a paste at this box.
  const head = model.value.slice(0, index)
  const tail = model.value.slice(index + typed.length)
  const next = digits(head + typed + tail)
  input.value = at(index)
  apply(next, Math.min(index + typed.length, props.length - 1))
}
function onPaste(index: number, event: ClipboardEvent) {
  event.preventDefault()
  const pasted = digits(event.clipboardData?.getData('text') ?? '')
  if (!pasted) return
  const next = digits(model.value.slice(0, index) + pasted)
  apply(next, Math.min(index + pasted.length, props.length - 1))
}
function onKey(index: number, event: KeyboardEvent) {
  if (event.key === 'Backspace') {
    event.preventDefault()
    if (at(index)) apply(model.value.slice(0, index) + model.value.slice(index + 1), index)
    else if (index > 0) apply(model.value.slice(0, index - 1) + model.value.slice(index), index - 1)
  } else if (event.key === 'ArrowLeft') {
    event.preventDefault()
    focusBox(index - 1)
  } else if (event.key === 'ArrowRight') {
    event.preventDefault()
    focusBox(index + 1)
  } else if (event.key === 'Home') focusBox(0)
  else if (event.key === 'End') focusBox(props.length - 1)
}
watch(model, value => {
  boxes.value.forEach((box, index) => {
    box.value = value[index] ?? ''
  })
})
defineExpose({ focus: () => focusBox(model.value.length) })
</script>

<template>
  <div role="group" :aria-label="label" class="flex justify-between gap-1 sm:gap-2">
    <input
      v-for="index in length"
      :key="index"
      :ref="el => { if (el) boxes[index - 1] = el as HTMLInputElement }"
      :value="at(index - 1)"
      :aria-label="t('Kodun {n}. hanesi', { n: index })"
      :aria-invalid="invalid || undefined"
      :disabled="disabled"
      :autocomplete="index === 1 ? 'one-time-code' : 'off'"
      inputmode="numeric"
      pattern="[0-9]*"
      :maxlength="length"
      class="aspect-[4/5] min-h-0 w-full min-w-0 max-w-14 rounded-md border border-input bg-surface p-0 text-center font-heading text-2xl font-semibold text-foreground caret-primary tabular-nums transition-colors placeholder:text-muted-foreground focus-visible:border-primary focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-danger"
      @input="onInput(index - 1, $event)"
      @paste="onPaste(index - 1, $event)"
      @keydown="onKey(index - 1, $event)"
      @focus="($event.target as HTMLInputElement).select()"
    />
  </div>
</template>
