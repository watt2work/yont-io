<script setup lang="ts">
import { sourceLabel } from '../navigation'
import { tr } from './format'
import { useWorkspace } from './workspace'
const id = defineModel<string>({ required: true })
defineProps<{ label: string; optional?: boolean; exclude?: string }>()
const w = useWorkspace()
</script>
<template>
  <label
    >{{ label
    }}<select v-model="id" :required="!optional">
      <option value="">{{ optional ? tr('None', 'Yok') : tr('Select a tag', 'Tag seçin') }}</option>
      <option v-for="t in w.allTraces.filter((t) => t.id !== exclude)" :key="t.id" :value="t.id">
        {{ t.name }} · {{ sourceLabel(t.source) }} {{ t.unit }}
      </option>
    </select></label
  >
</template>
