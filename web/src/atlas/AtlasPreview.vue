<script setup lang="ts">
import { computed, inject } from 'vue'
import { ArrowUpRight, ChevronDown, Layers3, MapPin, Zap } from 'lucide-vue-next'
import { number, utc } from '../api'
import { powerEquipment, useFacilityPower } from '../facilityPower'
import { usable } from '../fleetMap'
import { t } from '../i18n'
import { local, settingsKey } from '../landing'
import { qualityLabel, sourceLabel } from '../navigation'
import type { AtlasSite } from './sites'

const props = defineProps<{ sites: AtlasSite[]; selected?: AtlasSite; status: string; clock: number }>()
defineEmits<{ select: [id: string]; open: [event: MouseEvent] }>()
const { layout } = inject(settingsKey)!
const siteId = computed(() => props.selected?.id || '')
const equipment = computed(() => powerEquipment(props.selected?.equipment || [])?.id || '')
const power = useFacilityPower(siteId, equipment)
const sample = computed(() => power.data.value)
const stale = computed(() => sample.value && props.clock - Date.parse(sample.value.source_time) > 60000)
const live = computed(() => !props.status && !power.error.value && usable(sample.value ?? undefined, props.clock, 'MW'))
const destination = computed(() => ({ name: 'atlas', query: { site: siteId.value, equipment: equipment.value || undefined } }))
</script>

<template>
  <div class="atlas-top">
    <span class="atlas-kind"><Layers3 :size="20"/><span>{{ local(layout.atlas_label) }}<small :class="{ 'is-live': live }">{{ t(live ? 'Canlı dijital ikiz' : 'Dijital ikiz') }}</small></span></span>
    <label v-if="sites.length > 1" class="atlas-select" :title="t('Atlas tesisi')">
      <MapPin :size="15"/><select :value="siteId" :aria-label="t('Atlas tesisi')" @change="$emit('select', ($event.target as HTMLSelectElement).value)">
        <option v-for="site in sites" :key="site.id" :value="site.id">{{ site.name }}</option>
      </select><ChevronDown :size="13"/>
    </label>
  </div>
  <component :is="selected ? 'RouterLink' : 'div'" :to="selected ? destination : undefined" class="atlas-entry"
    :aria-label="selected ? local(layout.atlas_label) + ' · ' + selected.name : undefined" @click.capture="$emit('open', $event)">
    <span v-if="status" class="atlas-preview-status" role="status">{{ t(status) }}</span>
    <div v-if="selected" class="atlas-caption">
      <h2>{{ selected.name }}</h2>
      <div class="atlas-reading">
        <span v-if="sample?.normalized_value != null"><Zap :size="14"/>{{ number(sample.normalized_value) }} {{ sample.normalized_unit }}</span>
        <span v-if="selected.model === 'illustrative'">{{ t('Temsili model') }}</span>
      </div>
      <div class="atlas-timestamp">
        <template v-if="selected.error || power.error.value">{{ t('Ölçüm okunamadı.') }}</template>
        <template v-else-if="sample">
          {{ t(selected.site.synthetic ? 'Sentetik' : 'Son ölçüm') }} · {{ sourceLabel(sample.source) }} ·
          <time :datetime="sample.source_time" :title="utc(sample.source_time) + ' UTC'">{{ utc(sample.source_time, Boolean(stale)) }} UTC</time>
          <strong v-if="stale"> · {{ t('1 dakikadan eski') }}</strong>
          <strong v-if="sample.quality?.toLowerCase() !== 'good'"> · {{ qualityLabel(sample.quality) }}</strong>
        </template>
        <template v-else>{{ t(power.loading.value ? 'Ölçüm yükleniyor…' : 'Veri yok') }}</template>
      </div>
    </div>
    <span v-if="selected" class="atlas-arrow" aria-hidden="true"><ArrowUpRight :size="23"/></span>
  </component>
</template>
