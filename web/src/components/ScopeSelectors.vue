<script setup lang="ts">
import { t } from '../i18n'
import { assetName } from '../navigation'
import { ChevronsUpDown } from 'lucide-vue-next'
import type { Asset } from '../api'
defineProps<{
  busy: boolean; site: string; sites: { id: string; name: string }[]; all: boolean; equipment: string; equipmentOptions: Asset[]
  label?: string
}>()
const emit = defineEmits<{ site: [value: string]; equipment: [value: string] }>()
</script>
<template>
  <div class="selectors">
    <label class="site-selector"><span>{{ label ?? t('Tesis') }}</span>
      <select :disabled="busy" :aria-label="label ?? t('Tesis')" :value="site" @change="emit('site', ($event.target as HTMLSelectElement).value)">
        <option v-if="all" value="">{{ t('Tüm tesisler') }}</option>
        <option v-for="item in sites" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <ChevronsUpDown :size="13" aria-hidden="true" />
    </label>
    <label v-if="equipmentOptions.length" class="site-selector equipment-selector"><span>{{ t('Ekipman') }}</span>
      <select :disabled="busy" :aria-label="t('Ekipman')" :value="equipment" @change="emit('equipment', ($event.target as HTMLSelectElement).value)">
        <option v-for="asset in equipmentOptions" :key="asset.id" :value="asset.id">{{ assetName(asset) }}</option>
      </select>
      <ChevronsUpDown :size="13" aria-hidden="true" />
    </label>
  </div>
</template>
