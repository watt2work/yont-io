<script setup lang="ts">
import { ref, watch } from 'vue'
import { inputTime, readTime, type Period } from './model'
import { tr } from './format'
const p = defineModel<Period>({ required: true }),
  a = ref(''),
  b = ref('')
watch(
  () => [p.value.start, p.value.end],
  () => {
    if (Number.isFinite(p.value.start)) a.value = inputTime(p.value.start)
    if (Number.isFinite(p.value.end)) b.value = inputTime(p.value.end)
  },
  { immediate: true },
)
function update() {
  p.value = { start: readTime(a.value), end: readTime(b.value) }
}
</script>
<template>
  <label
    >{{ tr('From (UTC)', 'Başlangıç (UTC)')
    }}<input v-model="a" type="datetime-local" step="any" required @input="update" /></label
  ><label
    >{{ tr('To (UTC)', 'Bitiş (UTC)')
    }}<input v-model="b" type="datetime-local" step="any" required @input="update"
  /></label>
</template>
