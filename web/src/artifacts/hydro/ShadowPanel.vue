<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { t } from '../../i18n'
import { b, caseText, useCaseIndex, type Facility } from './model'
import ShadowWorkspace from './ShadowWorkspace.vue'
import './model-cards.css'

const props = defineProps<{ sites: Facility[] }>()
const route = useRoute()
const router = useRouter()
const index = useCaseIndex(() => props.sites)
const choices = computed(() => index.available.value.filter(site => site.events_enabled))
const facility = computed(() => choices.value.find(site => site.site_id === route.query.site) ??
  (route.query.site ? undefined : choices.value[0]))
const equipment = computed(() => facility.value?.equipment.find(item => item.id === route.query.equipment) ?? facility.value?.equipment[0])
const item = computed(() => facility.value?.cases.find(model => model.id === route.query.case) ?? facility.value?.cases[0])
function select(field: 'site' | 'equipment' | 'case', event: Event) {
  const value = (event.target as HTMLSelectElement).value
  void router.replace({ name: 'events', query: {
    tab: 'hydro-models',
    site: field === 'site' ? value : facility.value?.site_id,
    equipment: field === 'site' ? undefined : field === 'equipment' ? value : equipment.value?.id,
    case: field === 'case' ? value : item.value?.id,
  } })
}
</script>
<template>
  <section class="hydro-models hydro-shadow" aria-labelledby="hydro-shadow-heading">
    <header><h2 id="hydro-shadow-heading">{{ b('Model shadow monitoring', 'Model gölge izleme') }}</h2></header>
    <p>{{ b('Test and replay observations in this view are stored as evaluation evidence. The operational alarm list is separate.', 'Bu görünümdeki deneme ve tekrar gözlemleri değerlendirme kanıtı olarak saklanır. İşletme alarmları ayrı listelenir.') }}</p>
    <p v-for="failure in (index.data.value ?? []).filter(part => part.error)" :key="failure.id" class="notice error" role="alert">
      {{ sites.find(site => site.id === failure.id)?.name }} · {{ t(failure.error) }}
      <button type="button" @click="index.refresh">{{ b('Retry', 'Yeniden dene') }}</button>
    </p>
    <div v-if="choices.length" class="hydro-controls">
      <label>{{ b('Model facility', 'Model tesisi') }}
        <select :value="facility?.site_id ?? ''" @change="select('site', $event)">
          <option v-if="!facility" disabled value="">{{ b('Choose a facility', 'Tesis seçin') }}</option>
          <option v-for="site in choices" :key="site.site_id" :value="site.site_id">{{ site.facility.name }}</option>
        </select>
      </label>
      <template v-if="facility">
        <label>{{ b('Model equipment', 'Model ekipmanı') }}
          <select :value="equipment?.id" @change="select('equipment', $event)">
            <option v-for="asset in facility.equipment" :key="asset.id" :value="asset.id">{{ asset.name }}</option>
          </select>
        </label>
        <label>{{ b('Hydro case', 'Hidroelektrik vaka') }}
          <select :value="item?.id" @change="select('case', $event)">
            <option v-for="model in facility.cases" :key="model.id" :value="model.id">{{ model.id }} · {{ caseText(model).title }}</option>
          </select>
        </label>
      </template>
    </div>
    <ShadowWorkspace v-if="facility && equipment && item" :key="[facility.site_id, equipment.id, item.id].join(':')"
      :facility="facility" :equipment="equipment" :item="item" />
    <p v-else role="status">{{ index.loading.value ? b('Loading facilities…', 'Tesisler yükleniyor…') : b('Choose an authorized hydro facility with model equipment.', 'Model ekipmanı bulunan yetkili bir hidroelektrik tesis seçin.') }}</p>
  </section>
</template>
