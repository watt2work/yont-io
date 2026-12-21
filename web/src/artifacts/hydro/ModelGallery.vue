<script setup lang="ts">
import { ChevronDown } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { t } from '../../i18n'
import CaseThumbnail from '../CaseThumbnail.vue'
import { b, caseText, useCaseIndex, type Facility, type HydroCase } from './model'
import CaseWorkspace from './CaseWorkspace.vue'
import './model-cards.css'

const props = defineProps<{ sites: Facility[] }>()
const route = useRoute()
const index = useCaseIndex(() => props.sites)
const siteFilter = ref('')
const equipmentFilter = ref('')
const open = ref('')
const candidates = index.available
const activeFacility = computed(() => candidates.value.find(item => item.site_id === siteFilter.value) ?? candidates.value[0])
const currentEquipment = computed(() => {
  const choices = activeFacility.value?.equipment
  const requested = equipmentFilter.value || route.query.equipment
  return choices?.find(item => item.id === requested) ?? choices?.[0]
})
const cards = computed(() => {
  if (siteFilter.value && activeFacility.value) return activeFacility.value.cases
  const union = new Map<string, HydroCase>()
  for (const site of candidates.value) for (const item of site.cases) if (!union.has(item.id)) union.set(item.id, item)
  return Array.from(union.values()).sort((left, right) => left.id.localeCompare(right.id))
})
const selectedScope = computed(() => [activeFacility.value?.site_id, currentEquipment.value?.id].join(':'))
watch(selectedScope, () => { open.value = '' }, { flush: 'sync' })
watch(() => route.query.equipment, () => { equipmentFilter.value = '' }, { flush: 'sync' })
let openedLink = ''
watch([selectedScope, () => route.query.hydroCase], () => {
  const id = route.query.hydroCase
  if (typeof id === 'string' && id !== openedLink && activeFacility.value?.cases.some(candidate => candidate.id === id)) {
    openedLink = id
    open.value = id
  } else if (!id) openedLink = ''
}, { immediate: true })
function chooseSite(event: Event) {
  siteFilter.value = (event.target as HTMLSelectElement).value
  equipmentFilter.value = ''
}
function openCard(item: HydroCase) {
  if (open.value === item.id) {
    open.value = ''
    return
  }
  if (!activeFacility.value?.cases.some(candidate => candidate.id === item.id)) {
    siteFilter.value = candidates.value.find(site => site.cases.some(candidate => candidate.id === item.id))?.site_id ?? ''
    equipmentFilter.value = ''
  }
  open.value = item.id
}
</script>

<template>
  <section v-if="cards.length || index.data.value?.some(part => part.error)" class="hydro-models" aria-labelledby="hydro-model-heading">
    <header>
      <h2 id="hydro-model-heading">{{ b('Hydro anomaly detection', 'Hidroelektrik anomali tespiti') }}</h2>
    </header>
    <div v-if="activeFacility" class="hydro-controls">
      <label v-if="candidates.length > 1">{{ b('Model facility', 'Model tesisi') }}
        <select :value="siteFilter" @change="chooseSite">
          <option value="">{{ b('All authorized hydro facilities', 'Tüm yetkili hidroelektrik tesisleri') }}</option>
          <option v-for="site in candidates" :key="site.site_id" :value="site.site_id">{{ site.facility.name }}</option>
        </select>
      </label>
      <label>{{ b('Model equipment', 'Model ekipmanı') }}
        <select :value="currentEquipment?.id" @change="equipmentFilter = ($event.target as HTMLSelectElement).value">
          <option v-for="item in activeFacility.equipment" :key="item.id" :value="item.id">{{ activeFacility.facility.name }} · {{ item.name }}</option>
        </select>
      </label>
    </div>
    <p v-for="failure in (index.data.value ?? []).filter(part => part.error)" :key="failure.id" class="notice error" role="alert">
      {{ sites.find(site => site.id === failure.id)?.name }} · {{ t(failure.error) }}
      <button type="button" @click="index.refresh">{{ b('Retry', 'Yeniden dene') }}</button>
    </p>
    <div class="hydro-card-grid">
      <article v-for="item in cards" :key="item.id" class="hydro-card" :aria-label="caseText(item).title"
        :data-open="open === item.id ? '' : undefined" :data-hydro-case="item.id">
        <h3>
          <button type="button" class="hydro-card-button" :aria-expanded="open === item.id"
            :aria-controls="'hydro-card-' + item.id" @click="openCard(item)">
            <CaseThumbnail :case-id="item.id" />
            <span class="hydro-case-caption">
              <span class="hydro-case-id" aria-hidden="true">{{ item.id }}</span>
              <span>{{ caseText(item).title }}</span>
            </span>
            <ChevronDown :size="16" aria-hidden="true" :style="{ transform: open === item.id ? 'rotate(180deg)' : undefined }" />
          </button>
        </h3>
        <p class="muted">{{ caseText(item).summary }}</p>
        <div :id="'hydro-card-' + item.id" :hidden="open !== item.id">
          <CaseWorkspace v-if="open === item.id && activeFacility && currentEquipment" :key="item.id + selectedScope"
            :item="item" :facility="activeFacility" :equipment="currentEquipment" :panel-id="'hydro-tab-' + item.id" />
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.hydro-card-button { gap: 8px; align-items: center; }
.hydro-case-caption { display: grid; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
</style>
