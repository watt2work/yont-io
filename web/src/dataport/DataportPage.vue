<script setup lang="ts">
import { Button, RequestErrorNotice, StateNotice } from '../ui'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { request, requestFailure, session, type RequestFailure } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { fetchTags, type Query, type Result, type SavedSearch, type SelectedTag, type Site } from './model'
import type { DateFormat } from './time'
import type { PlatformSite } from '../platform'
import TagSearch from './TagSearch.vue'
import TimeRange from './TimeRange.vue'
import Results from './Results.vue'
import './dataport.css'

const props = defineProps<{ sites: Site[] }>()
const route = useRoute()
const recordView = computed(() => route.query.view === 'live' || Boolean(route.query.site && (route.query.known || route.query.history === 'true')))
const PlatformModule = defineAsyncComponent(() => import('../components/PlatformModule.vue'))
const SeriesPage = defineAsyncComponent(() => import('../components/SeriesPage.vue'))
const sites = computed(() => session.value?.site_catalog ? props.sites : props.sites.filter(s => s.id === session.value?.site_id))
const platformSites = computed(() => sites.value.filter((s): s is PlatformSite => 'modules' in s))
const tags = shallowRef<SelectedTag[]>([]), result = shallowRef<Result>()
const busy = ref(false), saving = ref(false)
const queryFailure = shallowRef<RequestFailure>()
const failedPreference = shallowRef<{ format: DateFormat; failure: RequestFailure }>()
const format = ref<DateFormat>('locale')
const library = useLoad(async signal => {
  if (recordView.value) return undefined
  return request<{date_format: DateFormat; searches: SavedSearch[]}>('/session/dataport', 'GET', undefined, signal)
})
watch(() => library.data.value, state => { if (state) format.value = state.date_format })
let controller: AbortController | undefined
const life = new AbortController()
onBeforeUnmount(() => { controller?.abort(); life.abort() })
watch(() => sites.value.map(s => s.id).sort().join('/'), () => {
  const granted = new Set(sites.value.map(s => s.id))
  tags.value = tags.value.filter(tag => granted.has(tag.site))
  controller?.abort(); busy.value = false; result.value = undefined; queryFailure.value = undefined
})
async function saveFormat(value: DateFormat) {
  saving.value = true
  failedPreference.value = undefined
  try {
    await request('/session/dataport/preferences','PUT',{date_format:value},life.signal)
    format.value = value
  } catch (cause) {
    if (!life.signal.aborted) failedPreference.value = { format: value, failure: requestFailure(cause) }
  }
  finally { saving.value = false }
}
const output = ref<HTMLElement>()
async function fetchData(query: Query) {
  controller?.abort()
  const abort = new AbortController()
  controller = abort
  busy.value = true; queryFailure.value = undefined; result.value = undefined
  try {
    const fetched = await fetchTags(tags.value, query, abort.signal)
    if (abort.signal.aborted) return
    result.value = fetched
    await nextTick()
    output.value?.focus({preventScroll:true})
    output.value?.scrollIntoView({block:'start'})
  } catch (cause) {
    if (!abort.signal.aborted) queryFailure.value = requestFailure(cause)
  } finally { if (!abort.signal.aborted) busy.value = false }
}
</script>
<template>
  <div v-if="recordView" class="stack">
    <RouterLink class="dp-live-link" :to="{name:'dataport',query:{site:route.query.site}}">{{ t('Tag sorgusuna dön') }}</RouterLink>
    <PlatformModule v-if="session?.site_catalog && !route.query.site" module-id="dataport" :sites="platformSites"/>
    <SeriesPage v-else/>
  </div>
  <div v-else class="stack dataport">
    <RequestErrorNotice v-if="library.failure.value" :title="t('Kayıtlı aramalar ve tarih biçimi yüklenemedi.')" :failure="library.failure.value">
      <Button @click="library.refresh">{{ t('Yeniden dene') }}</Button>
    </RequestErrorNotice>
    <div class="dp-columns">
      <TagSearch v-model="tags" :sites="sites" :searches="library.data.value?.searches || []" :library-ready="Boolean(library.data.value)" @reload="library.refresh"/>
      <TimeRange :count="tags.length" :loading="busy" :format="format" :saving="saving || library.loading.value" @fetch="fetchData" @format="saveFormat">
        <template #format-error>
          <RequestErrorNotice v-if="failedPreference" :title="t('Tarih biçimi kaydedilemedi.')" :failure="failedPreference.failure">
            <Button @click="saveFormat(failedPreference.format)">{{ t('Yeniden dene') }}</Button>
          </RequestErrorNotice>
        </template>
      </TimeRange>
    </div>
    <StateNotice variant="loading" v-if="busy">{{ t('Veriler çekiliyor…') }}</StateNotice>
    <RequestErrorNotice v-if="queryFailure" :title="t('Seçilen taglerin ölçümleri alınamadı.')" :failure="queryFailure"/>
    <div v-if="result" ref="output" tabindex="-1" :aria-label="t('Sonuç')"><Results :result="result" :format="format"/></div>
    <Teleport defer to="#page-actions">
      <RouterLink class="button subtle" :to="{name:'dataport',query:{...route.query,view:'live'}}">{{ t(session?.site_catalog && !route.query.site ? 'Canlı tesis ölçümleri' : 'Kayıt geçmişi ve revizyonlar') }}</RouterLink>
    </Teleport>
  </div>
</template>
