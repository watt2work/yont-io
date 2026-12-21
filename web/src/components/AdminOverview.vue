<script setup lang="ts">
import { Button, StateNotice } from '../ui'
import { t } from '../i18n'
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { Activity, ArrowUpRight, Building2, RefreshCw, Radio } from 'lucide-vue-next'
import PageHeader from '../adminshell/PageHeader.vue'
import { number, utc } from '../api'
import { rankedModules, readSiteOverview, systemStatus } from '../adminOverview'
import { useLoad } from '../context'
import { usageModuleLabel } from '../navigation'
import type { PlatformSite } from '../platform'

const props = defineProps<{ sites: PlatformSite[] }>()
const snapshot = useLoad(async signal => {
  const sites = await Promise.all(props.sites.map(site => readSiteOverview(site, signal)))
  return { sites, at: new Date().toISOString() }
})
const entries = computed(() => snapshot.data.value?.sites ?? [])
const rows = computed(() => entries.value.map(entry => ({ ...entry, ...systemStatus(entry.system) })))
const systemComplete = computed(() => entries.value.length > 0 && entries.value.every(row => row.system))
const usageComplete = computed(() => entries.value.length > 0 && entries.value.every(row => row.usage))
const usageSites = computed(() => entries.value.filter(row => row.usage).map(row => row.site))
const activeSources = computed(() => systemComplete.value ? rows.value.reduce((sum, row) => sum + (row.active ?? 0), 0) : null)
const ranked = computed(() => rankedModules(entries.value))
const actions = computed(() => usageComplete.value ? ranked.value.reduce((sum, row) => sum + row.total, 0) : null)
const top = computed(() => ranked.value.slice(0, 5))
const peak = computed(() => top.value[0]?.total || 1)
const palette = ['var(--series-blue)', 'var(--amber)', 'var(--series-green)', 'var(--violet)', 'var(--rose)', 'var(--cyan)']
function siteColor(id: string) {
  const hash = Array.from(id).reduce((value, letter) => (value * 31 + letter.charCodeAt(0)) >>> 0, 0)
  return palette[hash % palette.length]
}
const refreshVisible = () => { if (!document.hidden && !snapshot.loading.value) snapshot.refresh() }
let timer: number
onMounted(() => {
  timer = window.setInterval(refreshVisible, 30000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => { window.clearInterval(timer); document.removeEventListener('visibilitychange', refreshVisible) })
</script>

<template>
  <div class="overview-page">
  <PageHeader :title="t('Genel bakış')" :description="t('Tesislerin sağlığı, modül kullanımı ve etkin kullanıcılar tek bakışta.')">
    <template #meta><span v-if="snapshot.data.value" class="updated">{{ t('Son güncelleme') }} <time :datetime="snapshot.data.value.at">{{ utc(snapshot.data.value.at, false) }} UTC</time></span></template>
    <Button :disabled="snapshot.loading.value" @click="snapshot.refresh"><RefreshCw :size="14" :class="{ spin: snapshot.loading.value }" />{{ t('Yenile') }}</Button>
  </PageHeader>
  <StateNotice variant="loading" v-if="!snapshot.data.value && snapshot.loading.value">{{ t('Tesislerin durumu yükleniyor…') }}</StateNotice>
  <StateNotice variant="error" v-else-if="snapshot.error.value">
    {{ t(snapshot.error.value) }} <Button @click="snapshot.refresh">{{ t('Yeniden dene') }}</Button>
  </StateNotice>
  <div v-else class="overview">
    <dl class="summary-band" :aria-label="t('Yönetim özeti')">
      <div><span class="kpi-icon" aria-hidden="true"><Building2 :size="18" /></span><dt>{{ t('Yönetilen tesis') }}</dt><dd>{{ number(sites.length) }}</dd></div>
      <div><span class="kpi-icon" aria-hidden="true"><Radio :size="18" /></span><dt>{{ t('Etkin veri kaynağı') }}</dt><dd>{{ number(activeSources) }}</dd></div>
      <div><span class="kpi-icon" aria-hidden="true"><Activity :size="18" /></span><dt>{{ t('Son 7 günde işlem') }}</dt><dd>{{ number(actions) }}</dd></div>
    </dl>

    <section class="panel" aria-labelledby="facility-status-title">
      <div class="overview-head">
        <h2 id="facility-status-title">{{ t('Tesislerin durumu') }}</h2>
      </div>
      <div v-for="row in rows.filter(item => item.errors.length)" :key="row.site.id" class="partial" role="status">
        <strong>{{ row.site.name }}</strong> · {{ row.errors.map(text => t(text)).join(' ') }}
      </div>
      <table class="health-table" :aria-label="t('Tesislerin durumu')">
        <thead><tr><th scope="col">{{ t('Tesis') }}</th><th scope="col">{{ t('MQTT bağlantısı') }}</th><th scope="col">{{ t('Etkin kaynak') }}</th><th scope="col">{{ t('Bekleyen ölçüm') }}</th><th scope="col"><span class="sr">{{ t('Tesis ayrıntısı') }}</span></th></tr></thead>
        <tbody>
          <tr v-for="row in rows" :key="row.site.id" :data-module-site="row.site.id">
            <th scope="row" class="site-title">{{ row.site.name }}<code>{{ row.site.id }}</code></th>
            <td><span class="mobile-label" aria-hidden="true">{{ t('MQTT bağlantısı') }}</span><span class="connection" :data-state="row.connection"><i aria-hidden="true"></i>{{ t(row.connection) }}</span></td>
            <td><span class="mobile-label" aria-hidden="true">{{ t('Etkin kaynak') }}</span>{{ row.system ? number(row.active) + ' / ' + number(row.system.items.length) : '—' }}</td>
            <td><span class="mobile-label" aria-hidden="true">{{ t('Bekleyen ölçüm') }}</span><span v-if="row.pending !== null">{{ number(row.pending) }}</span><span v-else><span aria-hidden="true">—</span><span class="sr">{{ t('Sayı bilinmiyor') }}</span></span></td>
            <td class="drill"><RouterLink :to="{ name: 'admin', params: { tab: 'system' }, query: { site: row.site.id } }" :aria-label="t('{name} sistemini aç', { name: row.site.name })">{{ t('Sistemi aç') }} <ArrowUpRight :size="15" /></RouterLink></td>
          </tr>
        </tbody>
      </table>
    </section>

    <div class="analysis-panes">
      <section class="panel" aria-labelledby="module-usage-title">
        <div class="overview-head chart-head">
          <div><h2 id="module-usage-title">{{ t('Modül kullanımı') }}</h2><p>{{ t('Son 7 gün · işlem sayısına göre ilk 5') }}</p></div>
          <ul class="legend" :aria-label="t('Grafikteki tesisler')"><li v-for="site in usageSites" :key="site.id"><i aria-hidden="true" :style="{ background: siteColor(site.id) }"></i>{{ site.name }}</li></ul>
        </div>
        <p v-if="!usageComplete && usageSites.length" class="partial">{{ t('Grafik, kullanım verisi alınabilen tesisleri gösteriyor.') }}</p>
        <p v-if="!usageSites.length" class="empty">{{ t('Tesislerin kullanım verileri alınamadı.') }}</p>
        <p v-else-if="!top.length" class="empty">{{ t('Son 7 günde kayıtlı işlem yok.') }}</p>
        <div v-else class="bars">
          <details v-for="row in top" :key="row.module">
            <summary :aria-label="t('{module}, {count} işlem, tesis dağılımı', { module: usageModuleLabel(row.module), count: number(row.total) })">
              <span class="module-name">{{ usageModuleLabel(row.module) }}</span>
              <span class="bar-track" aria-hidden="true"><span class="bar" :style="{ width: (100 * row.total / peak) + '%' }"><i v-for="site in usageSites" :key="site.id" :style="{ flexGrow: row.counts.get(site.id) || 0, background: siteColor(site.id) }"></i></span></span>
              <strong>{{ number(row.total) }}</strong>
            </summary>
            <ul class="breakdown"><li v-for="site in usageSites" :key="site.id"><span>{{ site.name }}</span> {{ number(row.counts.get(site.id) || 0) }}</li></ul>
          </details>
        </div>
      </section>
      <section class="panel users" aria-labelledby="active-users-title">
        <div class="overview-head"><h2 id="active-users-title">{{ t('Etkin kullanıcılar') }}</h2></div>
        <table :aria-label="t('Tesis bazında etkin kullanıcılar')">
          <thead><tr><th scope="col">{{ t('Tesis') }}</th><th scope="col">{{ t('Son 24 saat') }}</th><th scope="col">{{ t('Son 7 gün') }}</th></tr></thead>
          <tbody><tr v-for="row in rows" :key="row.site.id"><th scope="row">{{ row.site.name }}</th><td>{{ number(row.usage?.daily_active) }}</td><td>{{ number(row.usage?.weekly_active) }}</td></tr></tbody>
        </table>
      </section>
    </div>
  </div>
  </div>
</template>

<style scoped>
.overview { display: grid; gap: 22px; min-width: 0; }
.overview .panel { border-color: var(--line); border-radius: 10px; }
.overview-page { display: grid; gap: 20px; min-width: 0; }
.updated { color: var(--dim); font-size: var(--text-sm); }
.spin { animation: ov-spin 1s linear infinite; }
@keyframes ov-spin { to { transform: rotate(360deg); } }
.summary-band { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 0; }
.summary-band > div { position: relative; min-width: 0; display: grid; grid-template-columns: 1fr auto; align-items: end; row-gap: 14px; padding: 18px 20px; background: var(--panel); border: 1px solid var(--line); border-radius: 10px; }
.summary-band > div:first-child { background: var(--tint); border-color: var(--tint-border); }
.kpi-icon { grid-column: 2; grid-row: 1; display: inline-flex; width: 34px; height: 34px; align-items: center; justify-content: center; border-radius: 8px; background: var(--surface); color: var(--accent); border: 1px solid var(--line); }
.summary-band > div:first-child .kpi-icon { background: var(--panel); border-color: var(--tint-border); }
.summary-band dt { grid-column: 1; grid-row: 1; align-self: start; color: var(--dim); font-size: var(--text-base); font-weight: 560; line-height: 1.4; }
.summary-band dd { grid-column: 1 / -1; grid-row: 2; font-size: var(--text-2xl); line-height: 1.05; font-weight: 650; letter-spacing: -.04em; margin: 0; font-variant-numeric: tabular-nums; }
.overview-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px 16px; padding: 16px 20px; border-bottom: 1px solid var(--line); }
.overview-head h2 { font-size: var(--text-lg); line-height: 1.35; }
.overview-head p, .update-controls > span { color: var(--dim); font-size: var(--text-sm); }
.overview-head p { margin-top: 4px; }
.update-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 7px 14px; }
.update-controls time { font-variant-numeric: tabular-nums; }
.refresh { min-height: 34px; padding: 5px 12px; font-size: var(--text-base); border-color: var(--control-line); background: transparent; }
.refresh svg, .drill a { color: var(--accent); }
.overview table { font-size: var(--text-md); }
.overview table th, .overview table td { padding: 13px 20px; vertical-align: middle; }
.overview table thead th { background: var(--surface); border-block: 1px solid var(--line); color: var(--dim); font-size: var(--text-sm); }
.overview tbody th { background: transparent; color: var(--text); font-size: var(--text-md); white-space: normal; }
.overview tbody tr:last-child th { border-bottom: 0; }
.site-title code { display: block; font-size: var(--text-sm); font-weight: 400; color: var(--dim); margin-top: 4px; }
.connection, .drill a, .legend li { display: inline-flex; align-items: center; gap: 8px; }
.connection i { width: 10px; height: 10px; border-radius: 50%; border: 2px solid var(--amber); flex: none; }
.connection[data-state="Erişilebilir"] i { background: var(--success); border-color: var(--success); }
.connection[data-state="Erişilemiyor"] i { background: var(--danger); border-color: var(--danger); }
.drill { text-align: right; }
.drill a { font-weight: 600; font-size: var(--text-base); min-height: 32px; white-space: nowrap; }
.drill a:hover { text-decoration: underline; }
.partial { margin: 0 20px 12px; color: var(--amber); font-size: var(--text-base); }
.analysis-panes { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(280px, 1fr); gap: 16px; }
.legend, .breakdown { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 5px 14px; font-size: var(--text-sm); color: var(--dim); }
.legend i { width: 10px; height: 10px; border-radius: 2px; }
.bars { padding: 0 22px 17px; }
.bars details { border-radius: 5px; }
.bars summary { display: grid; grid-template-columns: minmax(70px, .24fr) minmax(0, 1fr) auto; align-items: center; gap: 14px; padding: 11px 0; cursor: pointer; font-size: var(--text-md); }
.bars summary:hover .module-name, .bars details[open] .module-name { color: var(--accent); }
.bars summary::-webkit-details-marker { display: none; }
.bars summary > strong { min-width: 3ch; text-align: right; font-weight: 590; font-variant-numeric: tabular-nums; }
.module-name { overflow-wrap: anywhere; }
.bar-track { display: flex; height: 18px; }
.bar { display: flex; border-radius: 3px; overflow: hidden; }
.bar i { flex-basis: 0; min-width: 0; }
.breakdown { padding: 3px 0 10px; justify-content: flex-end; font-variant-numeric: tabular-nums; }
.breakdown span { color: var(--dim); }
.users { padding-bottom: 13px; }
.mobile-label { display: none; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
@media (max-width: 1140px) {
  .overview table th, .overview table td { padding-inline: 13px; }
}
@media (max-width: 900px) {
  .analysis-panes { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 690px) {
  .overview { gap: 15px; }
  .summary-band { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .summary-band > div { padding: 14px 16px; row-gap: 8px; }
  .summary-band dd { font-size: var(--text-2xl); }
  .overview-head { padding: 15px; }
  .overview-head h2 { font-size: var(--text-lg); }
  .update-controls { gap: 6px 10px; }
  .health-table, .health-table tbody { display: block; }
  .health-table thead { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden; }
  .health-table tbody tr { display: grid; grid-template-columns: minmax(0, 1.2fr) repeat(2, minmax(0, 1fr)); gap: 10px 8px; align-items: start; padding: 12px 15px 15px; border-top: 1px solid var(--line); }
  .overview .health-table tbody td, .overview .health-table tbody th { padding: 0; border: 0; }
  .health-table .site-title { grid-column: span 2; }
  .health-table .drill { grid-column: 3; grid-row: 1; }
  .mobile-label { display: block; font-size: var(--text-xs); color: var(--dim); margin-bottom: 4px; }
  .health-table .connection { font-size: var(--text-sm); gap: 5px; }
  .bars { padding: 0 15px 14px; }
  .bars summary { gap: 9px; }
}
</style>
