<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { assetList, describeError, identity, type Asset } from '../api'
import { useLoad, useScope } from '../context'
import { assetName } from '../navigation'
import { t } from '../i18n'
import type { PlatformSite } from '../platform'
import PlatformModule from '../components/PlatformModule.vue'
import SeriesPage from '../components/SeriesPage.vue'
import Workbench from './Workbench.vue'
import { tr } from './format'
const props = defineProps<{ sites?: PlatformSite[] }>(),
  route = useRoute(),
  { scope, currentAsset, siteAsset } = useScope()
const all = computed(() => !!props.sites && !scope.value.site_id)
const catalog = useLoad(async (signal) => {
  if (!all.value) return []
  return Promise.all(
    (props.sites || []).map(async (site) => {
      try {
        const { assets } = await assetList(site.id, signal)
        return { site, assets, error: '' }
      } catch (e) {
        return { site, assets: [] as Asset[], error: describeError(e) }
      }
    }),
  )
})
const options = computed(() =>
  all.value
    ? (catalog.data.value || []).flatMap(({ site, assets }) =>
        assets
          .filter((a) => a.kind !== 'site' && a.signals?.length)
          .map((asset) => ({ id: site.id + '/' + asset.id, plant: site.name, site: site.id, asset })),
      )
    : currentAsset.value
      ? [
          {
            id: scope.value.site_id + '/' + currentAsset.value.id,
            plant: assetName(siteAsset.value) || scope.value.site_id,
            site: scope.value.site_id,
            asset: currentAsset.value,
          },
        ]
      : [],
)
const selected = ref('')
const choice = computed(
  () =>
    options.value.find((o) => o.id === selected.value) ||
    options.value.find((o) => o.asset.signals?.includes(String(route.query.signal || 'active_power'))) ||
    options.value[0],
)
const scopeKey = computed(() =>
  JSON.stringify([
    identity.value?.subject,
    choice.value?.id,
    ...['signal', 'source', 'series', 'start', 'end', 'known', 'history'].map((k) => route.query[k]),
  ]),
)
</script>
<template>
  <p
    v-for="failed in catalog.data.value?.filter((r) => r.error)"
    :key="failed.site.id"
    class="notice error"
    role="alert"
  >
    {{ failed.site.name }} · {{ t(failed.error) }}
    <button type="button" @click="catalog.refresh">{{ tr('Retry', 'Yeniden dene') }}</button>
  </p>
  <Workbench v-if="choice" :key="scopeKey" :site="choice.site" :plant="choice.plant" :asset="choice.asset"
    ><template v-if="all" #scope
      ><select
        :value="choice.id"
        :aria-label="tr('Analysis equipment', 'Analiz ekipmanı')"
        @change="selected = ($event.target as HTMLSelectElement).value"
      >
        <option v-for="o in options" :key="o.id" :value="o.id">{{ o.plant }} / {{ assetName(o.asset) }}</option>
      </select></template
    ></Workbench
  >
  <p v-else class="notice" role="status">
    {{
      catalog.loading.value
        ? tr('Loading equipment…', 'Ekipmanlar yükleniyor…')
        : tr('No accessible equipment in this scope.', 'Bu kapsamda erişilebilir ekipman yok.')
    }}
  </p>
  <section id="trend-records" class="tw-source-records">
    <h2>{{ tr('Source records', 'Kaynak kayıtları') }}</h2>
    <PlatformModule v-if="all && sites" module-id="trend" :sites="sites" /><SeriesPage v-else-if="currentAsset" />
  </section>
</template>
