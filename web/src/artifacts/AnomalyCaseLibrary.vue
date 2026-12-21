<script setup lang="ts">
import { ChevronDown } from 'lucide-vue-next'
import { computed, ref, useId, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { language } from '../preferences'
import AnomalyCaseDetail from './AnomalyCaseDetail.vue'
import CaseThumbnail from './CaseThumbnail.vue'
import { allowsCfbView, cfbEquipment, useCfbAccess } from './cfb/monitor'
import {
  categories, cfbFacilityReference, copy, evidenceBadge, matchesCase, technologies, useCaseLibrary, type CaseCategory,
  type CaseLibrarySite, type Technology,
} from './case-library'

const props = defineProps<{ sites: CaseLibrarySite[]; equipmentId?: string }>()
const route = useRoute()
const router = useRouter()
const galleryId = useId()
const library = useCaseLibrary(() => props.sites, () => props.equipmentId)
const collections = computed(() => library.current.value?.collections ?? [])
const cfbScope = useCfbAccess(() => props.sites, () => collections.value.some(group => group.technology === 'cfb') &&
  allowsCfbView(typeof route.query.site === 'string' ? route.query.site : '', props.equipmentId))
const failed = computed(() => Boolean(library.current.value?.partialFailure))
const selected = computed(() => typeof route.query.anomalyCase === 'string' ? route.query.anomalyCase : '')
const search = ref('')
const category = ref<CaseCategory | ''>('')
const technology = ref<Technology | ''>('')
const availableCategories = computed(() => {
  const used = new Set(collections.value.flatMap(group => group.cases.map(item => item.category)))
  return (Object.keys(categories) as CaseCategory[]).filter(item => used.has(item))
})
const shown = computed(() => collections.value.flatMap(group => {
  if (technology.value && group.technology !== technology.value) return []
  const cases = group.cases.filter(item => (!category.value || item.category === category.value) && matchesCase(item, search.value))
  return cases.length ? [{ ...group, cases }] : []
}))
const shownSelection = computed(() => shown.value.some(group => group.cases.some(item => item.id === selected.value))
  ? selected.value : '')

watch(library.scopeKey, () => {
  search.value = ''
  category.value = ''
  technology.value = ''
}, { flush: 'sync' })

watch(shownSelection, (id, previous) => {
  const anchor = id || (!selected.value ? previous : '')
  if (!anchor) return
  // The portal scrolls to the top after query navigation. Bring the linked card back into view.
  requestAnimationFrame(() => {
    if (shownSelection.value === id) {
      document.getElementById(galleryId + '-' + anchor)?.closest('article')?.scrollIntoView({ block: 'nearest' })
    }
  })
}, { flush: 'post', immediate: true })

function toggleCase(id: string) {
  void router.push({ path: route.path, query: { ...route.query, anomalyCase: selected.value === id ? undefined : id }, hash: route.hash })
}
</script>

<template>
  <section v-if="collections.length || failed" class="anomaly-library" :aria-label="copy('Anomaly case library', 'Anomali vaka kütüphanesi')">
    <header class="case-library-head">
      <h2>{{ copy('Anomaly case library', 'Anomali vaka kütüphanesi') }}</h2>
    </header>
    <p v-if="failed" class="notice error" role="alert">
      {{ copy('Some case collections could not be loaded.', 'Bazı vaka koleksiyonları yüklenemedi.') }}
      <button type="button" @click="library.retry">{{ copy('Retry', 'Yeniden dene') }}</button>
    </p>
    <div v-if="collections.length" class="case-library-controls">
      <label>
        {{ copy('Search cases', 'Vaka ara') }}
        <input v-model="search" type="search" />
      </label>
      <label>
        {{ copy('Category', 'Kategori') }}
        <select v-model="category">
          <option value="">{{ copy('All categories', 'Tüm kategoriler') }}</option>
          <option v-for="item in availableCategories" :key="item" :value="item">{{ categories[item][language] }}</option>
        </select>
      </label>
      <label v-if="collections.length > 1">
        {{ copy('Technology', 'Teknoloji') }}
        <select v-model="technology">
          <option value="">{{ copy('All technologies', 'Tüm teknolojiler') }}</option>
          <option v-for="group in collections" :key="group.technology" :value="group.technology">{{ technologies[group.technology][language] }}</option>
        </select>
      </label>
    </div>
    <p v-if="collections.length && !shown.length" class="empty" role="status">
      {{ copy('No cases match the current filters.', 'Geçerli filtrelere uyan vaka yok.') }}
    </p>
    <section v-for="group in shown" :key="group.technology" class="case-collection" :aria-label="technologies[group.technology][language]">
      <h3>{{ technologies[group.technology][language] }}</h3>
      <p v-if="group.technology === 'cfb' && group.reference_only" class="case-reference">{{ cfbFacilityReference[language] }}</p>
      <div class="case-grid">
        <article v-for="item in group.cases" :key="item.id" class="case-card"
          :data-anomaly-case="item.id" :data-open="selected === item.id ? '' : undefined" :aria-label="item[language].title">
          <h4>
            <button type="button" class="case-toggle" :aria-expanded="selected === item.id"
              :aria-controls="galleryId + '-' + item.id" @click="toggleCase(item.id)">
              <CaseThumbnail :case-id="item.id" />
              <span class="case-caption">
                <span class="case-code" aria-hidden="true">{{ item.id }}</span>
                <span>{{ item[language].title }}</span>
              </span>
              <ChevronDown :size="16" aria-hidden="true" />
            </button>
          </h4>
          <p class="case-symptom">{{ item[language].symptom }}</p>
          <p class="case-evidence">{{ evidenceBadge(item) }}</p>
          <div :id="galleryId + '-' + item.id" :hidden="selected !== item.id">
            <AnomalyCaseDetail v-if="selected === item.id" :item="item" :technology="group.technology"
              :monitor="group.technology === 'cfb' ? cfbScope : undefined" :direct-monitor="equipmentId === cfbEquipment" />
          </div>
        </article>
      </div>
    </section>
  </section>
</template>

<style scoped>
.anomaly-library { min-width: 0; margin-block: 0 24px; }
.anomaly-library :is(h2, h3, h4, p) { margin: 0; }
.case-library-head h2 { font-size: var(--text-xl); }
.anomaly-library .notice { margin-block: 10px; }
.case-library-controls { display: flex; align-items: end; flex-wrap: wrap; gap: 8px 12px; margin-block: 14px; }
.case-library-controls label { display: grid; gap: 4px; flex: 0 1 240px; min-width: 0; }
.case-library-controls :is(input, select) { min-width: 0; width: 100%; }
.case-collection + .case-collection { margin-block-start: 18px; }
.case-collection h3 { margin-block: 10px; font-size: var(--text-base); }
.case-collection .case-reference { margin-block-end: 10px; color: var(--muted); font-size: var(--text-sm); }
.case-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 265px), 1fr)); align-items: start; gap: 10px; }
.case-card { min-width: 0; padding: 12px 14px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
.case-card[data-open] { grid-column: 1 / -1; border-color: var(--accent); }
.case-toggle {
  display: flex; justify-content: start; align-items: center; gap: 8px;
  width: 100%; min-height: 42px; padding: 0; border: 0; background: none;
  color: inherit; text-align: start; font: inherit; font-weight: 650; white-space: normal;
}
.case-toggle > svg { flex: 0 0 auto; margin-inline-start: auto; }
.case-card[data-open] .case-toggle > svg { transform: rotate(180deg); }
.case-caption { display: grid; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
.case-code { color: var(--accent); font-size: var(--text-xs); }
.anomaly-library .case-symptom { color: var(--muted); font-size: var(--text-sm); margin-block: 4px 0; }
.anomaly-library .case-evidence { color: var(--dim); font-size: var(--text-xs); margin-block: 8px 0; }
@media (max-width: 580px) {
  .case-library-controls label { flex: 1 1 100%; }
}
</style>
