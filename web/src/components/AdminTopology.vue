<script setup lang="ts">
import { Button } from '../ui'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Activity, ArrowDownLeft, ArrowRight, ArrowUp, ArrowUpRight, ChevronDown, Coins, Cpu, Database, GitBranch, HardDrive, Mail, Monitor, Radio, RefreshCw, Server, Users, type LucideIcon } from 'lucide-vue-next'
import { readSiteSystem, systemStatus } from '../adminOverview'
import { describeError, identity, number, session, utc } from '../api'
import { useLoad } from '../context'
import { t } from '../i18n'
import { sourceLabel } from '../navigation'
import type { PlatformSite } from '../platform'
import { topologyViews, diagramFor, label, nodeName, glossary } from '../topology/graph'
import PageHeader from '../adminshell/PageHeader.vue'
import TopologyDiagram from './TopologyDiagram.vue'
import ModelTopologyStatus from './ModelTopologyStatus.vue'

const props = defineProps<{ sites: PlatformSite[] }>()
const route = useRoute()
const router = useRouter()
type Profile = 'demo' | 'multi-site' | 'standalone'
const names: Record<Profile,string> = {demo:'Sentetik filo', 'multi-site':'Çoklu tesis', standalone:'Tek tesis'}
const installed = computed<Profile>(() => session.value?.simulation === 'fleet-demo' ? 'demo' : identity.value?.site_catalog ? 'multi-site' : 'standalone')
function owner(v: typeof topologyViews[number] | undefined): Profile | undefined {
  if (!v || v.availability === 'shared') return
  if (v.availability === 'demo') return 'demo'
  return v.id === 'demo' || v.id === 'standalone' ? v.id : 'multi-site'
}
const profile = computed<Profile>(() => {
  const selectedProfile = String(route.query.profile || '')
  return owner(topologyViews.find(v => v.id === route.query.view)) ??
    (Object.hasOwn(names, selectedProfile) ? selectedProfile as Profile : installed.value)
})
const reference = computed(() => profile.value !== installed.value)
const views = computed(() => topologyViews.filter(v => !owner(v) || owner(v) === profile.value)
  .sort((a,b)=>Number(!owner(a))-Number(!owner(b))))
const view = computed(() => views.value.find(item => item.id === route.query.view) ?? views.value[0])
function sitesFor(group: Profile) {
  return group === installed.value ? props.sites : [{id:'example', name:t('Örnek tesis')}]
}
const graphic = computed(() => diagramFor(view.value, sitesFor(profile.value)))
function chooseProfile(event: Event) {
  const next = (event.target as HTMLSelectElement).value as Profile
  term.value = ''
  void router.replace({path:route.path,query:{...route.query,profile:next===installed.value ? undefined : next,view:undefined,node:undefined}})
}
const selection = computed(() => String(route.query.node || ''))
const term = ref('')
const searchable = (value: string) => value.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replaceAll('ı', 'i')
const matches = computed(()=>{
  const q=searchable(term.value.trim())
  if(!q)return []
  return topologyViews.flatMap(v=>{
    const group = owner(v) ?? profile.value
    const d=diagramFor(v,sitesFor(group))
    return d.nodes.filter(n=>searchable([nodeName(n),label(n.caption),label(n.description),n.interface,n.records,n.boundary&&label(n.boundary),
      ...d.links.filter(e=>e.from.key===n.key||e.to.key===n.key).map(e=>label(e.label))].join(' ')).includes(q))
      .map(n=>({view:v.id,section:label(v.name)+(owner(v) ? ' · '+t(names[group]) : ''),node:n.key,name:nodeName(n)}))
  })
})
function jump(id:string,node:string){
  term.value=''
  void inspectNode(node, id, true)
}
const inspector = ref<HTMLElement>()
const diagramSection = ref<HTMLElement>()
const allExpanded = ref(false)
function detailPanels() {
  return Array.from(diagramSection.value?.querySelectorAll('details') ?? [])
}
function syncExpanded() {
  const panels = detailPanels()
  allExpanded.value = panels.length > 0 && panels.every(panel => panel.open)
}
function toggleDetails() {
  const expand = !detailPanels().every(panel => panel.open)
  for (const panel of detailPanels()) panel.open = expand
  syncExpanded()
}
watch(() => view.value.id, () => {
  for (const panel of detailPanels()) panel.open = false
  allExpanded.value = false
})
const selected = computed(() => graphic.value.nodes.find(node => node.key === selection.value)
  ?? graphic.value.nodes.find(node => node.id === view.value.initial) ?? graphic.value.nodes[0])
const nearby = computed(() => graphic.value.links.filter(edge => edge.from.key === selected.value.key || edge.to.key === selected.value.key)
  .map(edge => ({ incoming: edge.to.key === selected.value.key, other: edge.to.key === selected.value.key ? edge.from : edge.to, label: edge.label })))

const icons: Record<string, LucideIcon> = { demo: Monitor, deployment: Monitor, hardware: Cpu, measurements: GitBranch, storage: HardDrive, monitoring: Activity, people: Users, delivery: GitBranch, economics: Coins, operations: Database, 'mail-flow': Mail }
async function inspectNode(key: string, viewId = view.value.id, reveal = false) {
  const group=owner(topologyViews.find(v=>v.id===viewId)) ?? profile.value
  await router.replace({path:route.path,query:{...route.query,profile:group===installed.value ? undefined : group,view:viewId,node:key}})
  if (reveal || window.matchMedia('(max-width:760px)').matches) {
    await nextTick()
    inspector.value?.focus({ preventScroll: true })
    inspector.value?.scrollIntoView({ block: 'center' })
  }
}
function returnToDiagram() {
  diagramSection.value?.querySelector<HTMLButtonElement>('[data-node-key][aria-pressed="true"]')?.focus()
}
function chooseView(id: string) {
  void router.replace({ name: 'admin', params: { tab: 'topology' }, query: { ...route.query, view: id,node:undefined } })
}

const now = ref(Date.now())
const live = useLoad(signal => Promise.all(props.sites.map(async site => {
  try { return { id: site.id, system: await readSiteSystem(site, signal) } }
  catch (error) { return { id: site.id, error: describeError(error) } }
})))
const rows = computed(() => props.sites.map(site => {
  const reply = live.data.value?.find(row => row.id === site.id)
  const system = reply?.system
  const broker = system?.topology?.find(reading => reading.target === 'MQTT bağlantısı')
  return { site, system, error: reply?.error, observed: broker?.observed_at, ...systemStatus(system, now.value) }
}))
function refresh() {
  now.value = Date.now()
  live.refresh()
}
const refreshVisible = () => { if (!reference.value && !document.hidden && !live.loading.value) refresh() }
let sampleTimer: number
let clockTimer: number
onMounted(() => {
  sampleTimer = window.setInterval(refreshVisible, 15000)
  clockTimer = window.setInterval(() => { now.value = Date.now() }, 1000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => {
  window.clearInterval(sampleTimer)
  window.clearInterval(clockTimer)
  document.removeEventListener('visibilitychange', refreshVisible)
})
</script>

<template>
  <div class="topology">
    <PageHeader :title="t('Sistem topolojisi')" :description="t('Tesislerin, hizmetlerin ve veri yollarının bağlantıları')">
      <label class="profile-select"><Server :size="15" aria-hidden="true" />{{ t('Kurulum profili') }}
        <select :value="profile" :aria-label="t('Kurulum profili')" @change="chooseProfile">
          <option v-for="(name,id) in names" :key="id" :value="id">{{ t(name) }} · {{ t(id===installed ? 'Çalışan kurulum' : 'Referans') }}</option>
        </select></label>
    </PageHeader>
    <div class="topology-intro"><p>{{ t(reference ? 'Bu referans şeması örnek bir tesisin yerleşimini gösterir. Oklar veri yönünü gösterir. Canlı tesis okumaları için çalışan kurulum profilini seçin.' : 'Önce kurulum görünümünden başlayın. Oklar bağlantının yönünü gösterir. Bir bileşen seçtiğinizde görevi, taşıdığı veri ve komşuları açılır. Canlı ölçümlerin zamanı aşağıda her tesis için gösterilir.') }}</p>
      <label>{{ t('Topolojide ara') }}<input v-model="term" type="search" :placeholder="t('Bileşen, protokol, tablo veya bağlantı')"/></label>
      <ul v-if="term.trim()" class="topology-search"><li v-if="!matches.length">{{ t('Bu seçim için kayıt yok.') }}</li><li v-for="m in matches" :key="m.view+'/'+m.node"><Button @click="jump(m.view,m.node)">{{ m.name }}<small>{{ m.section }}</small></Button></li></ul>
    </div>
    <div class="view-options" role="group" :aria-label="t('Topoloji görünümleri')">
      <button v-for="item in views" :key="item.id" type="button" :aria-pressed="view.id === item.id" @click="chooseView(item.id)">
        <component :is="icons[item.id] ?? GitBranch" :size="16" aria-hidden="true"/>{{ label(item.name) }}
      </button>
    </div>

    <ModelTopologyStatus v-if="(view.id === 'hydro-monitor' || view.id === 'cfb-monitor') && !reference" :key="view.id" :sites="sites" :monitor="view.id === 'cfb-monitor' ? 'cfb' : 'hydro'" />
    <section ref="diagramSection" class="diagram-card" :aria-label="label(view.name)" @toggle.capture="syncExpanded">
      <div class="diagram-head">
        <div><h3>{{ label(view.name) }}</h3><p>{{ label(view.description) }}</p></div>
        <div class="diagram-tools"><span class="direction"><ArrowRight :size="17" aria-hidden="true"/>{{ label(view.direction) }}</span>
          <button type="button" :aria-expanded="allExpanded" @click="toggleDetails">{{ t(allExpanded ? 'Ayrıntıları daralt' : 'Tüm ayrıntıları aç') }}</button></div>
      </div>
      <ol class="flow-guide"><li v-for="(step,i) in view.guide" :key="i"><strong>{{ label(step.title) }}</strong><p>{{ label(step.detail) }}</p></li></ol>
      <TopologyDiagram :diagram="graphic" :selected="selected.key" @select="inspectNode"/>
      <div class="inspector" :aria-label="t('Bileşen ayrıntıları')" role="region">
        <div>
          <p class="field-label">{{ t('Seçili bileşen') }}</p>
          <h3 ref="inspector" tabindex="-1" aria-live="polite">{{ nodeName(selected) }}</h3>
          <p class="explanation">{{ label(selected.description) }}</p>
          <dl v-if="selected.interface || selected.records || selected.boundary" class="tech-facts">
            <template v-if="selected.interface"><dt>{{ t('Arayüz / protokol') }}</dt><dd><code>{{ selected.interface }}</code></dd></template>
            <template v-if="selected.records"><dt>{{ t('Kayıtlar / alanlar') }}</dt><dd><code>{{ selected.records }}</code></dd></template>
            <template v-if="selected.boundary"><dt>{{ t('Çalışma koşulu') }}</dt><dd>{{ label(selected.boundary) }}</dd></template>
          </dl>
          <button type="button" class="back-to-graph" @click="returnToDiagram"><ArrowUp :size="13" aria-hidden="true"/>{{ t('Çizime dön') }}</button>
        </div>
        <div>
          <p class="field-label">{{ t('Doğrudan bağlantılar') }}</p>
          <ul class="neighbours">
            <li v-for="edge in nearby" :key="edge.other.key">
              <Button @click="inspectNode(edge.other.key)">
                <component :is="edge.incoming ? ArrowDownLeft : ArrowUpRight" :size="16" aria-hidden="true"/>
                <span>{{ nodeName(edge.other) }}<small>{{ t(edge.incoming ? 'Gelen bağlantı' : 'Giden bağlantı') }} · {{ label(edge.label) }}</small></span>
              </Button>
            </li>
          </ul>
        </div>
      </div>
      <details :key="view.id" class="edge-list">
        <summary><ChevronDown :size="15" aria-hidden="true"/>{{ t('Tüm bağlantılar') }} <span>{{ number(graphic.links.length, 0) }}</span></summary>
        <ul><li v-for="edge in graphic.links" :key="edge.from.key + ':' + edge.to.key">
          <span>{{ nodeName(edge.from) }} <ArrowRight :size="13" :aria-label="t('Bağlantı yönü')" role="img" /> {{ nodeName(edge.to) }}</span>
          <small>{{ label(edge.label) }}</small>
        </li></ul>
      </details>
      <details :key="view.id+'-inventory'" class="inventory"><summary>{{ t('Tüm bileşen ayrıntıları') }} · {{ graphic.nodes.length }}</summary>
        <article v-for="n in graphic.nodes" :key="n.key"><Button @click="inspectNode(n.key)">{{ nodeName(n) }}</Button><p>{{ label(n.description) }}</p><code v-if="n.interface">{{ n.interface }}</code> <code v-if="n.records">{{ n.records }}</code><p v-if="n.boundary">{{ label(n.boundary) }}</p></article></details>
      <details class="inventory"><summary>{{ t('Kurulum kaynakları') }} · {{ view.inputs.length }}</summary><ul><li v-for="path in view.inputs" :key="path"><code>{{ path }}</code></li></ul></details>
      <details class="inventory"><summary>{{ t('Terimler') }}</summary><dl class="tech-facts"><template v-for="g in glossary" :key="g.term"><dt>{{ g.term }}</dt><dd>{{ label(g.meaning) }}</dd></template></dl></details>
    </section>

    <section v-if="!reference" class="live panel" aria-labelledby="topology-live-heading">
      <header><div><h3 id="topology-live-heading"><Radio :size="18" aria-hidden="true"/>{{ t('Tesislerden canlı okumalar') }}</h3>
        <p>{{ t('Her satır ilgili tesisin izleme verisini ve broker’ın son gözlem zamanını gösterir.') }}</p></div>
        <Button :disabled="live.loading.value" @click="refresh"><RefreshCw :size="15" aria-hidden="true"/>{{ t('Yenile') }}</Button></header>
      <p v-if="live.loading.value && !live.data.value" class="live-note" role="status">{{ t('Tesislerin durumu yükleniyor…') }}</p>
      <div class="facility-readings">
        <article v-for="row in rows" :key="row.site.id" :data-topology-site="row.site.id">
          <h4><RouterLink :to="{name:'admin',params:{tab:'system'},query:{site:row.site.id}}">{{ row.site.name }} <ArrowUpRight :size="14" aria-hidden="true"/></RouterLink></h4>
          <p v-if="row.error" role="status" class="live-note">{{ t(row.error) }}</p>
          <dl><div><dt>{{ t('MQTT bağlantısı') }}</dt><dd :data-state="row.connection" class="broker"><i aria-hidden="true"/>{{ t(row.connection) }}</dd></div>
            <div><dt>{{ t('Bekleyen ölçüm') }}</dt><dd>{{ row.pending === null ? t('İzlenemiyor') : number(row.pending, 0) }}</dd></div>
            <div><dt>{{ t('Kayıtlı kaynaklar') }}</dt><dd>{{ row.system?.items.map(item => sourceLabel(item.source_id)).join(' · ') || '—' }}</dd></div>
            <div><dt>{{ t('Broker gözlemi') }}</dt><dd><time v-if="row.observed" :datetime="row.observed">{{ utc(row.observed, false) }} UTC</time><template v-else>—</template></dd></div>
          </dl>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.profile-select{display:flex;align-items:center;gap:8px;color:var(--dim);font-size:var(--text-sm)}.profile-select select{max-width:100%}
.topology-intro label{width:min(100%,310px)}.topology-intro input{width:100%}.diagram-tools{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px}.diagram-tools button{font-size:var(--text-sm);min-height:30px}
.topology-intro{position:relative;display:flex;align-items:end;gap:14px;justify-content:space-between;flex-wrap:wrap}.topology-intro p{max-width:76ch;font-size:var(--text-base);color:var(--dim)}.topology-intro label{display:grid;gap:4px;font-size:var(--text-sm);color:var(--dim)}.topology-search{position:absolute;z-index:4;right:0;top:95%;width:min(100%,440px);max-height:310px;overflow:auto;padding:8px;list-style:none;background:var(--panel);border:1px solid var(--line);border-radius:6px}.topology-search button{width:100%;justify-content:space-between;text-align:start}.topology-search small{color:var(--dim)}
.flow-guide{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:12px 25px;margin:0;padding:12px 20px 14px 36px;border-bottom:1px solid var(--line);font-size:var(--text-base)}.flow-guide li::marker{color:var(--accent);font-weight:700}.flow-guide p,.inventory p{color:var(--dim);font-size:var(--text-sm);line-height:1.45;margin:3px 0}
.tech-facts{display:grid;grid-template-columns:minmax(72px,auto) 1fr;gap:5px 12px;font-size:var(--text-sm)}.tech-facts dt{font-weight:650}.tech-facts dd{margin:0;overflow-wrap:anywhere;color:var(--dim)}.inventory{border-top:1px solid var(--line);padding:9px 20px;font-size:var(--text-base)}.inventory summary{cursor:pointer;color:var(--accent);font-weight:600}.inventory article{margin-block:10px}.inventory code{overflow-wrap:anywhere;font-size:var(--text-xs)}.inventory ul{padding-left:18px;columns:2}.inventory li{break-inside:avoid}.inventory button{min-height:25px;padding:2px 6px}.direction{max-width:100%;white-space:normal!important}
.topology { display: grid; gap: 14px; min-width: 0; }
.topology-heading, .diagram-head, .live header { display: flex; align-items: center; justify-content: space-between; gap: 12px 20px; flex-wrap: wrap; }
.topology-heading h2 { font: 650 var(--text-2xl)/1.18 var(--heading-font); letter-spacing: -.035em; }
.topology-heading > span, .direction, .live h3, .facility-readings h4 a { display: inline-flex; align-items: center; gap: 7px; }
.topology-heading > span, .direction { color: var(--dim); font-size: var(--text-sm); }
.view-options { display: flex; flex-wrap: wrap; gap: 5px; width: fit-content; padding: 4px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); }
.view-options button { min-height: 34px; border: 1px solid transparent; border-radius: 5px; padding: 6px 11px; font-size: var(--text-base); color: var(--dim); background: transparent; }
.view-options button:hover { color: var(--text); background: var(--hover); }
.view-options button[aria-pressed="true"] { color: var(--accent); background: var(--tint); border-color: var(--tint-border); }
.diagram-card { border: 1px solid var(--line); background: var(--panel); border-radius: 8px; }
.diagram-head, .live header { padding: 17px 20px; border-bottom: 1px solid var(--line); }
.topology h3 { margin: 0; font: 640 var(--text-lg)/1.3 var(--heading-font); }
.diagram-head p, .live header p { margin: 4px 0 0; font-size: var(--text-base); color: var(--dim); }
.direction { white-space: nowrap; }
.direction svg, .live h3 svg { color: var(--accent); }
.inspector { display: grid; grid-template-columns: minmax(0,1.2fr) minmax(0,1fr); gap: 18px 30px; padding: 17px 20px; border-top: 1px solid var(--line); }
.field-label { margin: 0 0 6px; color: var(--dim); font-size: var(--text-sm); font-weight: 650; }
.inspector h3 { font-size: var(--text-lg); }
.back-to-graph { display: none; }
.explanation { margin: 5px 0 0; color: var(--dim); font-size: var(--text-base); line-height: 1.55; max-width: 70ch; }
.neighbours, .edge-list ul { list-style: none; padding: 0; margin: 0; }
.neighbours { display: flex; gap: 5px; flex-wrap: wrap; }
.neighbours button { border-color: var(--line); border-radius: 5px; padding: 5px 8px; font-size: var(--text-sm); text-align: start; font-weight: 600; }
.neighbours button svg { color: var(--accent); }
.neighbours small, .edge-list small { display: block; color: var(--dim); font-weight: 450; font-size: var(--text-xs); }
.edge-list { border-top: 1px solid var(--line); }
.edge-list summary { cursor: pointer; display: flex; align-items: center; gap: 8px; padding: 11px 20px; font-size: var(--text-base); font-weight: 600; color: var(--accent); }
.edge-list summary::-webkit-details-marker { display: none; }
.edge-list:not([open]) summary svg { transform: rotate(-90deg); }
.edge-list summary span { color: var(--dim); font-variant-numeric: tabular-nums; }
.edge-list ul { padding: 0 20px 14px; }
.edge-list li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 3px 12px; padding: 6px 0; border-top: 1px solid var(--line); font-size: var(--text-base); }
.edge-list li svg { vertical-align: middle; color: var(--accent); }
.live header button { font-size: var(--text-base); padding: 5px 10px; min-height: 32px; }
.facility-readings { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,280px),1fr)); }
.facility-readings article { padding: 12px 20px 14px; }
.facility-readings article + article { border-inline-start: 1px solid var(--line); }
.facility-readings h4 { margin: 0 0 7px; font-size: var(--text-md); }
.facility-readings dl { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 12px; margin: 0; }
.facility-readings dt { color: var(--dim); font-size: var(--text-xs); }
.facility-readings dd { margin: 2px 0 0; font-size: var(--text-base); font-weight: 550; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.broker { display: flex; align-items: center; gap: 6px; }
.broker i { width: 7px; height: 7px; border-radius: 50%; background: var(--amber); }
.broker[data-state="Erişilebilir"] i { background: var(--success); }
.broker[data-state="Erişilemiyor"] i { background: var(--danger); }
.live-note { color: var(--dim); padding-inline: 20px; font-size: var(--text-base); }
article .live-note { color: var(--amber); padding: 0; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media(max-width:760px) {
  .inspector { grid-template-columns: 1fr; }
  .back-to-graph { display: inline-flex; margin-top: 8px; min-height: 32px; border-color: var(--line); font-size: var(--text-sm); }
  .topology-heading, .diagram-head, .live header { align-items: flex-start; }
  .diagram-head, .inspector, .live header, .facility-readings article { padding: 14px; }
  .view-options { display: grid; width: 100%; grid-template-columns: repeat(2,minmax(0,1fr)); }
  .facility-readings article + article { border-inline-start: 0; border-top: 1px solid var(--line); }
}
</style>
