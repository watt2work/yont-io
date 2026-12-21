<script setup lang="ts">
import { computed } from 'vue'
import { number } from '../../format'
import { t } from '../../i18n'
import { isLink, type Plant } from '../1-equipment'
import { type Connection, needsMainTransformer, type SldNode, singleLine, sldFigures, type Voltage } from './connection'
import { CLIMATE_KINDS, CLIMATES, type ClimateKind, type Corrosion, monthRange, type SiteCheck, siteChecks, type SiteProfile } from './site'

// Layer 2 screen: where the plant meets the network, and a single-line diagram drawn from the equipment layer.
const props = defineProps<{ plant: Plant }>()
const connection = defineModel<Connection>({ required: true })
const site = defineModel<SiteProfile>('site', { required: true })
const sld = computed(() => singleLine(props.plant, connection.value))
const fig = computed(() => sldFigures(props.plant, connection.value))
const main = computed(() => needsMainTransformer(props.plant, connection.value))
const stroke: Record<Voltage, string> = { hv: '#7c3aed', mv: '#dc2626', lv: '#2563eb', dc: '#16a34a' }

function set<K extends keyof Connection>(key: K, value: Connection[K]) { connection.value = { ...connection.value, [key]: value } }
const drawingOk = computed(() => isLink(connection.value.drawing))

// Site: the climate type fills in typical temperatures; each can then be set from the site's own design data.
function setSite<K extends keyof SiteProfile>(key: K, value: SiteProfile[K]) { site.value = { ...site.value, [key]: value } }
function setClimate(kind: ClimateKind) { site.value = { ...site.value, climate: kind, ...CLIMATES[kind], monthlyC: [...CLIMATES[kind].monthlyC] } }
function setMonth(month: number, value: number) {
  if (!Number.isFinite(value)) return
  const monthlyC = [...site.value.monthlyC]; monthlyC[month] = value; setSite('monthlyC', monthlyC)
}
const num = (event: Event) => Number((event.target as HTMLInputElement).value)
const climateName = (kind: ClimateKind) => ({
  temperate: t('Ilıman'), 'hot-dry': t('Sıcak ve kurak'), 'hot-humid': t('Sıcak ve nemli'), cold: t('Soğuk'), continental: t('Karasal'),
})[kind]
const MONTHS = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara']
const checks = computed(() => siteChecks(site.value, props.plant))
function checkText(check: SiteCheck) {
  const v = check.values
  switch (check.id) {
    case 'hvac-max': return t('En sıcak saat ({hot} °C) soğutma ünitesinin çalışma sınırını ({max} °C) aşıyor: daha uygun bir ünite seçin.', v)
    case 'hvac-derate': return t('En sıcak saatte ({hot} °C) soğutma kapasitesi düşer ({from} °C üstü). Kapasite kontrolü Hesap sayfasında.', v)
    case 'hvac-ok': return t('En sıcak saat ({hot} °C) soğutma ünitesinin kapasite düşüşü başlangıcının ({from} °C) altında.', v)
    case 'cold': return t('En soğuk saat {cold} °C: ısıtıcı ({heater} kW), yalıtım ve hücrelerin şarj sınırı gözden geçirilmeli.', v)
    case 'frost': return t('Don görülür ({cold} °C): ısıtıcı ({heater} kW) hücreleri şarj edilebilir sıcaklıkta tutar.', v)
    case 'altitude': return t('Rakım {altitude} m ({limit} m üstü): havayla soğuyan ekipmanın kapasitesi ve yalıtım aralıkları düşer; üretici eğrisine bakın.', v)
    case 'corrosion': return t('Korozyon sınıfı {cls}: kabin ve soğutma serpantinleri için kıyı/endüstri sınıfı kaplama gerekir.', v)
    case 'setback': return t('Binaya ya da sınıra mesafe {setback} m (örnek alt sınır {min} m). Yerel yangın mevzuatı ve itfaiye görüşü belirleyicidir.', v)
    case 'flood': return t('Taşkın bölgesi: temeller taşkın seviyesinin üstüne yükseltilmeli, kablo kanalları drenajlı olmalı.', v)
    default: return check.id
  }
}
const levelText = (level: SiteCheck['level']) => ({ ok: t('Uygun'), note: t('Not'), warning: t('Uyarı'), critical: t('Kritik') })[level]

function caption(node: SldNode): [string, string, string?] {
  const f = fig.value
  switch (node.kind) {
    case 'grid': return [t(connection.value.substation) || t('Şebeke'), `${number(f.gridKV, 1)} kV · ${connection.value.network === 'transmission' ? t('iletim') : t('dağıtım')}`]
    case 'meter': return [t('Sayaç'), t(connection.value.meter)]
    case 'breaker': return node.n ? [t('Kesici'), ''] : [t('Bağlantı kesicisi'), t(connection.value.feeder)]
    case 'main-transformer': return [t('Ana trafo'), `${number(f.gridKV, 1)} / ${number(f.mvKV, 1)} kV`]
    case 'mv-bus': return [t('OG barası'), `${number(f.mvKV, 1)} kV`]
    case 'aux': return [t('İç ihtiyaç'), t('yardımcı servis trafosu')]
    case 'transformer': return [t('Trafo {n}', { n: node.n }), `${number(f.trafoMVA, 2)} MVA · ${number(f.mvKV, 1)} / ${number(f.lvV / 1000, 2)} kV`]
    case 'lv-bus': return ['', '']
    case 'pcs': return [t('PCS {n}', { n: node.n }), `${number(f.pcsMVA, 2)} MVA`]
    case 'battery': return [t('Blok {n}', { n: node.n }), `${number(f.blockMWh, 2)} MWh`, `${number(f.rackV.min, 0)}–${number(f.rackV.max, 0)} V DC`]
  }
}
</script>

<template>
  <section class="layer grid">
    <header class="layer-head">
      <h2>{{ t('Şebeke ve saha') }}</h2>
      <p>{{ t('Tesisin şebekeye bağlandığı nokta ve ekipman katmanından çizilen tek hat şeması. Kendi şemanızın bağlantısını da ekleyebilirsiniz.') }}</p>
    </header>
    <h3 class="section-title">{{ t('Şebeke bağlantısı') }}</h3>
    <div class="form">
      <label>{{ t('Şebeke') }}
        <select :value="connection.network" @change="set('network', ($event.target as HTMLSelectElement).value as Connection['network'])">
          <option value="distribution">{{ t('Dağıtım (OG)') }}</option><option value="transmission">{{ t('İletim (YG)') }}</option>
        </select>
      </label>
      <label>{{ t('Bağlantı noktası') }}<input :value="t(connection.substation)" @change="set('substation', ($event.target as HTMLInputElement).value)"></label>
      <label>{{ t('Bağlantı gerilimi (kV)') }}<input type="number" min="0.4" step="0.1" :value="connection.busKV" @change="set('busKV', Number(($event.target as HTMLInputElement).value) || connection.busKV)"></label>
      <label>{{ t('Fider') }}<input :value="t(connection.feeder)" @change="set('feeder', ($event.target as HTMLInputElement).value)"></label>
      <label>{{ t('Sayaç yeri') }}<input :value="t(connection.meter)" @change="set('meter', ($event.target as HTMLInputElement).value)"></label>
      <label>{{ t('Kendi tek hat şemanız') }}<input type="url" placeholder="https://" :value="connection.drawing" @change="set('drawing', ($event.target as HTMLInputElement).value.trim())"></label>
    </div>
    <p v-if="connection.drawing && !drawingOk" class="error">{{ t('Bağlantı http:// ya da https:// ile başlamalı.') }}</p>
    <p v-else-if="drawingOk"><a :href="connection.drawing" target="_blank" rel="noopener noreferrer">{{ t('Tesisin kendi tek hat şemasını aç') }}</a></p>
    <p class="note">{{ main
      ? t('Bağlantı gerilimi tesisin OG seviyesinin üstünde: tesis kendi ana trafosuyla {kv} kV’a yükseltir.', { kv: number(fig.gridKV, 1) })
      : t('Tesis şebekeye kendi OG seviyesinde ({kv} kV) bağlanır.', { kv: number(fig.mvKV, 1) }) }}</p>

    <h3 class="section-title">{{ t('Saha profili') }}</h3>
    <p class="note">{{ t('Tesisin yaşadığı iklim ve yerin istekleri. İklim tipi tipik değerleri doldurur; projede sahanın kendi tasarım verileriyle değiştirin.') }}</p>
    <div class="form">
      <label>{{ t('İklim tipi') }}
        <select :value="site.climate" @change="setClimate(($event.target as HTMLSelectElement).value as ClimateKind)">
          <option v-for="kind in CLIMATE_KINDS" :key="kind" :value="kind">{{ climateName(kind) }}</option>
        </select>
      </label>
      <label>{{ t('En sıcak tasarım saati (°C)') }}<input type="number" step="1" :value="site.designHotC" @change="setSite('designHotC', num($event))"></label>
      <label>{{ t('En soğuk tasarım saati (°C)') }}<input type="number" step="1" :value="site.designColdC" @change="setSite('designColdC', num($event))"></label>
      <label>{{ t('Gün içi sıcaklık farkı (K)') }}<input type="number" min="0" step="1" :value="site.dailySwingK" @change="setSite('dailySwingK', Math.max(0, num($event)))"></label>
      <label>{{ t('Rakım (m)') }}<input type="number" min="0" step="50" :value="site.altitudeM" @change="setSite('altitudeM', Math.max(0, num($event)))"></label>
      <label>{{ t('Korozyon sınıfı (ISO 9223)') }}
        <select :value="site.corrosion" @change="setSite('corrosion', ($event.target as HTMLSelectElement).value as Corrosion)">
          <option value="C2">C2 · {{ t('kırsal') }}</option><option value="C3">C3 · {{ t('kentsel') }}</option>
          <option value="C4">C4 · {{ t('endüstri / kıyıya yakın') }}</option><option value="C5">C5 · {{ t('kıyı / ağır endüstri') }}</option>
        </select>
      </label>
      <label>{{ t('En yakın bina ya da sınır (m)') }}<input type="number" min="0" step="0.5" :value="site.setbackM" @change="setSite('setbackM', Math.max(0, num($event)))"></label>
      <label class="check"><input type="checkbox" :checked="site.floodZone" @change="setSite('floodZone', ($event.target as HTMLInputElement).checked)">{{ t('Taşkın bölgesinde') }}</label>
    </div>
    <details class="months">
      <summary>{{ t('Aylık ortalama sıcaklıklar') }}</summary>
      <table>
        <thead><tr><th>{{ t('Ay') }}</th><th>{{ t('Ortalama') }} (°C)</th><th>{{ t('Gündüz en yüksek') }} (°C)</th><th>{{ t('Gece en düşük') }} (°C)</th></tr></thead>
        <tbody><tr v-for="(name, m) in MONTHS" :key="name"><td>{{ t(name) }}</td>
          <td><input type="number" step="0.5" :value="site.monthlyC[m]" :aria-label="`${t(name)} · ${t('Ortalama')}`" @change="setMonth(m, num($event))"></td>
          <td>{{ number(monthRange(site, m).high, 1) }}</td><td>{{ number(monthRange(site, m).low, 1) }}</td></tr></tbody>
      </table>
    </details>
    <ul class="checks">
      <li v-for="check in checks" :key="check.id" :class="`lvl-${check.level}`"><strong>{{ levelText(check.level) }}</strong><span>{{ checkText(check) }}</span></li>
    </ul>

    <h3 class="section-title">{{ t('Tek hat şeması') }}</h3>
    <figure class="sld">
      <svg :viewBox="`0 0 ${sld.width} ${sld.height}`" role="img" :aria-label="t('Tek hat şeması')">
        <title>{{ t('Tek hat şeması') }}</title>
        <line v-for="(bus, i) in sld.buses" :key="`b${i}`" :x1="bus.x1" :x2="bus.x2" :y1="bus.y" :y2="bus.y" :stroke="stroke[bus.voltage]" stroke-width="5" stroke-linecap="round"/>
        <line v-for="(wire, i) in sld.wires" :key="`w${i}`" :x1="wire.from[0]" :y1="wire.from[1]" :x2="wire.to[0]" :y2="wire.to[1]" :stroke="stroke[wire.voltage]" stroke-width="2" :stroke-dasharray="wire.voltage === 'dc' ? '6 4' : undefined"/>
        <g v-for="node in sld.nodes" :key="node.id" :transform="`translate(${node.x} ${node.y})`">
          <template v-if="node.kind === 'transformer' || node.kind === 'main-transformer' || node.kind === 'aux'">
            <circle cy="-9" r="13" fill="var(--panel, #fff)" stroke="currentColor" stroke-width="2"/>
            <circle cy="9" r="13" fill="none" stroke="currentColor" stroke-width="2"/>
          </template>
          <rect v-else-if="node.kind === 'breaker'" x="-8" y="-8" width="16" height="16" fill="var(--panel, #fff)" stroke="currentColor" stroke-width="2"/>
          <template v-else-if="node.kind === 'meter'">
            <circle r="12" fill="var(--panel, #fff)" stroke="currentColor" stroke-width="2"/><text y="4" text-anchor="middle" class="sym">kWh</text>
          </template>
          <template v-else-if="node.kind === 'pcs'">
            <rect x="-18" y="-16" width="36" height="32" fill="var(--panel, #fff)" stroke="currentColor" stroke-width="2"/>
            <line x1="-18" y1="16" x2="18" y2="-16" stroke="currentColor"/><text x="-12" y="-4" class="sym">=</text><text x="4" y="12" class="sym">~</text>
          </template>
          <template v-else-if="node.kind === 'battery'">
            <rect x="-20" y="-14" width="40" height="28" fill="var(--panel, #fff)" stroke="currentColor" stroke-width="2"/>
            <line x1="-8" y1="-7" x2="-8" y2="7" stroke="currentColor" stroke-width="3"/><line x1="0" y1="-4" x2="0" y2="4" stroke="currentColor" stroke-width="2"/>
            <line x1="8" y1="-7" x2="8" y2="7" stroke="currentColor" stroke-width="3"/>
          </template>
          <template v-else-if="node.kind === 'grid'">
            <path d="M-14 -22 L0 -40 L14 -22 M-9 -28 H9 M0 -40 V-4" fill="none" stroke="currentColor" stroke-width="2"/>
          </template>
          <text v-if="caption(node)[0]" x="26" :y="node.kind === 'mv-bus' || node.kind === 'grid' ? -9 : -2" class="name">{{ caption(node)[0] }}</text>
          <text v-if="caption(node)[1]" x="26" :y="node.kind === 'mv-bus' || node.kind === 'grid' ? 16 : 12" class="sub">{{ caption(node)[1] }}</text>
          <text v-if="caption(node)[2]" x="26" y="25" class="sub">{{ caption(node)[2] }}</text>
        </g>
      </svg>
      <figcaption>
        <span><i :style="{ background: stroke.hv }"/>{{ t('YG') }}</span><span><i :style="{ background: stroke.mv }"/>{{ t('OG') }}</span>
        <span><i :style="{ background: stroke.lv }"/>{{ t('AG') }}</span><span><i :style="{ background: stroke.dc }"/>{{ t('DC') }}</span>
        <span>{{ t('Şema ekipman katmanından üretilir; proje şemasının yerini tutmaz.') }}</span>
      </figcaption>
    </figure>
  </section>
</template>

<style scoped>
.form { display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:12px; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); }
.note { margin:0; color:var(--dim, #5f6b78); font-size:var(--text-sm, 12.5px); }
.error { margin:0; color:var(--danger, #dc2626); font-size:var(--text-xs, 12px); }
.sld { margin:0; padding:14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); box-shadow:var(--shadow, none); overflow:auto; }
.sld svg { display:block; min-width:640px; width:100%; height:auto; color:var(--ink, #1c2733); }
.sld .name { font:600 12px var(--body-font, system-ui, sans-serif); fill:currentColor; }
.sld .sub { font:11px var(--body-font, system-ui, sans-serif); fill:var(--dim, #5d6b78); }
.sld .sym { font:600 10px var(--body-font, system-ui, sans-serif); fill:currentColor; }
figcaption { display:flex; flex-wrap:wrap; gap:6px 14px; margin-top:8px; color:var(--dim, #5d6b78); font-size:var(--text-xs, 12px); }
figcaption span { display:flex; align-items:center; gap:5px; }
figcaption i { width:14px; height:3px; }
.section-title { margin:6px 0 0; font-size:var(--text-sm, 12.5px); font-weight:650; color:var(--ink, #1c2733); text-transform:none; }
.check { display:flex; flex-direction:row; align-items:center; gap:8px; align-self:end; padding-bottom:8px; }
.check input { width:auto; height:auto; margin:0; }
.months { padding:10px 14px; border:1px solid var(--line, #e2e6ea); border-radius:var(--radius, 6px); background:var(--panel, #fff); }
.months summary { color:var(--accent, #2563eb); font-size:var(--text-sm, 12.5px); cursor:pointer; }
.months table { margin-top:8px; border-collapse:collapse; font-size:var(--text-xs, 12px); font-variant-numeric:tabular-nums; }
.months th, .months td { padding:3px 10px 3px 0; text-align:left; }
.months th { color:var(--dim, #5d6b78); font-weight:600; }
.months input { width:72px; }
.checks { display:grid; gap:6px; margin:0; padding:0; list-style:none; }
.checks li { display:flex; gap:10px; align-items:baseline; padding:8px 12px; border:1px solid; border-color:color-mix(in srgb, var(--tone) 45%, var(--line, #e2e6ea)); background:color-mix(in srgb, var(--tone) 9%, var(--panel, #fff)); border-radius:var(--radius, 6px); font-size:var(--text-sm, 12.5px); }
.checks strong { min-width:52px; font-size:var(--text-xs, 12px); }
.checks .lvl-ok { --tone:var(--success); }
.checks .lvl-note { --tone:var(--dim); }
.checks .lvl-warning { --tone:var(--amber); }
.checks .lvl-critical { --tone:var(--danger); }
</style>
